"""Seed-from-library: match an existing RomM ROM to a Minerva torrent.

Safety invariant: the library file is never written through a hardlink.
Fast path links only after a *paused* recheck proves byte-identity (and
unlinks before any resume on mismatch); download path verifies the inner
ROM hash before any library replacement, and mismatches park the attempt
for manual admin review (see resolve_seed_attempt).
"""

import asyncio
import os
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from rommie.celery_app import celery_app
from rommie.config import get_settings
from rommie.database import db
from rommie.models.romm_game import RomMGame
from rommie.models.seed_attempt import SeedAttempt
from rommie.sources.registry import get_source_registry
from rommie.sources.torrent.minerva import MinervaSource
from rommie.sources.torrent.qbittorrent import TorrentFile
from rommie.utils.crypto import calculate_hashes, hashes_exactly_match
from rommie.utils.logging import get_logger
from rommie.utils.paths import validate_path

logger = get_logger(__name__)

_ALL_HASH_ALGOS = ["crc32", "md5", "sha1", "sha256"]


def _normalized_hashes(hashes: dict[str, str] | None) -> dict[str, str]:
    return {
        str(algo).lower(): str(value).strip().lower()
        for algo, value in (hashes or {}).items()
        if value and str(value).strip()
    }


def _expected_hashes(game: RomMGame) -> dict[str, str]:
    return _normalized_hashes(
        {
            "crc32": game.crc32 or "",
            "md5": game.md5 or "",
            "sha1": game.sha1 or "",
            "sha256": game.sha256 or "",
        }
    )


def _hashes_match(actual: dict[str, str], expected: dict[str, str]) -> bool:
    """True when any expected algorithm matches (empty expected never matches)."""
    if not expected:
        return False
    return any(actual.get(algo) == value for algo, value in expected.items())


def _link_eligible(library_file: Path, target: TorrentFile) -> bool:
    """Fast-path gate: library file already is the torrent file (name+size)."""
    return (
        library_file.name == Path(target.name).name and library_file.stat().st_size == target.size
    )


def _replace_library_with_torrent_file(library_file: Path, torrent_zip: Path) -> Path:
    """Hardlink torrent_zip into the library at its DAT filename, replacing
    the old library file. The torrent path keeps its own name for the same
    inode, so qBittorrent keeps seeding the identical bytes."""
    desired = library_file.parent / torrent_zip.name
    tmp_link = desired.with_name(f"{desired.name}.seedtmp-{uuid4().hex[:8]}")
    os.link(torrent_zip, tmp_link)
    library_file.unlink(missing_ok=True)
    os.replace(tmp_link, desired)
    return desired


async def _update_attempt(attempt_id: UUID, **fields: Any) -> None:
    async with db.session() as session:
        attempt = await session.get(SeedAttempt, attempt_id)
        if attempt is None:
            return
        for key, value in fields.items():
            setattr(attempt, key, value)
        await session.commit()


async def _fail_attempt(attempt_id: UUID, message: str) -> dict:
    logger.warning("Seed attempt failed", attempt_id=str(attempt_id), error=message)
    await _update_attempt(attempt_id, state="failed", error_message=message)
    return {"success": False, "attempt_id": str(attempt_id), "error": message}


async def _resolve_source() -> MinervaSource | None:
    async with db.session() as session:
        registry = get_source_registry()
        await registry.initialize(session)
        source = registry.get_source("minerva")
        if source is None or not source.enabled or not isinstance(source, MinervaSource):
            return None
        return source


async def _trigger_rescan_best_effort() -> None:
    from rommie.romm.client import RomMClient

    client = RomMClient()
    try:
        await client.trigger_scan()
    except Exception as e:
        logger.warning("RomM rescan trigger failed after seeding", error=str(e))
    finally:
        await client.close()


async def _run_seed_attempt(attempt_id: UUID) -> dict:
    db.initialize()
    settings = get_settings()

    # --- Load snapshot, then release the session for the long network work.
    async with db.session() as session:
        attempt = await session.get(SeedAttempt, attempt_id)
        if attempt is None:
            return {"success": False, "error": "attempt not found"}
        game = await session.get(RomMGame, attempt.game_id)
        if game is None:
            return await _fail_attempt(attempt_id, "game not found in RomM mirror")
        game_name = game.name
        game_console = game.console
        expected = _expected_hashes(game)
        library_rel = game.file_path or ""

    library_base = Path(settings.romm.library_path)
    try:
        library_file = validate_path(library_base / library_rel, allowed_bases=[library_base])
    except ValueError as e:
        return await _fail_attempt(attempt_id, f"library file outside library path: {e}")
    if not library_file.is_file():
        return await _fail_attempt(attempt_id, f"library file not found: {library_file}")

    await _update_attempt(attempt_id, library_path=str(library_file), expected_hashes=expected)

    source = await _resolve_source()
    if source is None:
        return await _fail_attempt(attempt_id, "Minerva source is not enabled/configured")

    results = await source.search(game_name, game_console, expected)
    if not results:
        return await _fail_attempt(attempt_id, "no Minerva candidates found")
    try:
        await source.enrich_candidate_hashes(results, limit=5)
    except Exception as e:
        logger.warning("Seed candidate enrichment failed", error=str(e))
    result = next(
        (item for item in results if hashes_exactly_match(item.hashes, expected)),
        results[0],
    )
    magnet = result.download_url
    infohash = str((result.metadata or {}).get("infohash") or "").lower() or (
        _infohash_from_magnet(magnet)
    )
    qb = source.qbittorrent

    await qb.add_torrent(
        magnet,
        category=source.category,
        save_path=source.save_path,
        tags=["rommie-seed"],
        paused=True,
    )

    torrent_hash: str | None = None
    for _ in range(15):
        await asyncio.sleep(2)
        torrents = await qb.get_torrents(category=source.category)
        match = None
        if infohash:
            match = next((t for t in torrents if t.hash.lower() == infohash), None)
        if match is None:
            match = next(
                (t for t in torrents if t.name.lower() == result.game_name.lower()),
                next(
                    (t for t in torrents if result.game_name.lower() in t.name.lower()),
                    None,
                ),
            )
        if match is not None:
            torrent_hash = match.hash
            break

    if torrent_hash is None:
        return await _fail_attempt(attempt_id, "torrent not found in qBittorrent after adding")

    files: list[TorrentFile] = []
    for _ in range(15):
        files = await qb.get_torrent_files(torrent_hash)
        if files:
            break
        await asyncio.sleep(2)

    target = source._select_torrent_file(files, result.game_name)
    if target is None:
        return await _fail_attempt(attempt_id, "no matching ROM file in torrent")

    others = [f.index for f in files if f.index != target.index]
    if others:
        await qb.set_file_priority(torrent_hash, others, 0)
    await qb.set_file_priority(torrent_hash, [target.index], 1)

    info = await qb.get_torrent(torrent_hash)
    if info is None:
        return await _fail_attempt(attempt_id, "torrent disappeared from qBittorrent")
    try:
        torrent_abs = validate_path(
            Path(info.save_path) / target.name, allowed_bases=[Path(info.save_path)]
        )
    except ValueError as e:
        return await _fail_attempt(attempt_id, f"torrent file escapes save path: {e}")

    await _update_attempt(
        attempt_id,
        torrent_hash=torrent_hash,
        torrent_path=str(torrent_abs),
        candidate_path=str((result.metadata or {}).get("path") or ""),
    )

    # --- Fast path: library file already is the torrent file (name+size).
    if _link_eligible(library_file, target):
        torrent_abs.parent.mkdir(parents=True, exist_ok=True)
        if torrent_abs.exists() or torrent_abs.is_symlink():
            torrent_abs.unlink()
        os.link(library_file, torrent_abs)

        await qb.recheck_torrent(torrent_hash)
        progress: float | None = None
        for _ in range(60):
            current = await qb.get_torrent(torrent_hash)
            if current is None:
                break
            progress = current.progress
            if not current.state.startswith("checking"):
                break
            await asyncio.sleep(2)

        if progress is not None and progress >= 1.0:
            await qb.resume_torrent(torrent_hash)
            await _update_attempt(attempt_id, state="matched", recheck_progress=progress)
            return {"success": True, "attempt_id": str(attempt_id), "state": "matched"}

        # Mismatch: unlink BEFORE any resume so qBittorrent can never write
        # through the hardlink into the library file. Park for manual review.
        torrent_abs.unlink(missing_ok=True)
        await _update_attempt(attempt_id, state="mismatched", recheck_progress=progress)
        return {"success": True, "attempt_id": str(attempt_id), "state": "mismatched"}

    # --- Download path: fetch the zip, verify inner hash, then link/replace.
    await qb.resume_torrent(torrent_hash)
    await source.wait_for_completion(torrent_hash)

    info = await qb.get_torrent(torrent_hash)
    if info is None:
        return await _fail_attempt(attempt_id, "torrent disappeared from qBittorrent")
    resolved = Path(source._get_completed_file_path(info))

    from rommie.downloads.archive import maybe_extract_rom

    extracted = await maybe_extract_rom(
        resolved,
        Path(settings.downloads.staging_path) / f"seed-{attempt_id}" / "extracted",
        expected,
    )
    algos = list(expected.keys()) or list(_ALL_HASH_ALGOS)
    actual = calculate_hashes(extracted, algos)
    await _update_attempt(attempt_id, actual_hashes=actual)

    if not _hashes_match(actual, expected):
        await qb.pause_torrent(torrent_hash)
        await _update_attempt(attempt_id, state="mismatched", torrent_path=str(resolved))
        return {"success": True, "attempt_id": str(attempt_id), "state": "mismatched"}

    _replace_library_with_torrent_file(library_file, resolved)
    await _trigger_rescan_best_effort()
    await _update_attempt(attempt_id, state="linked", torrent_path=str(resolved))
    return {"success": True, "attempt_id": str(attempt_id), "state": "linked"}


@celery_app.task(bind=True, max_retries=1, default_retry_delay=60)
def seed_attempt_task(self: Any, attempt_id: str) -> dict:
    """Run one seed matching attempt (see _run_seed_attempt)."""
    return asyncio.run(_run_seed_attempt(UUID(attempt_id)))


async def resolve_seed_attempt(attempt_id: UUID, action: str) -> SeedAttempt:
    """Resolve a mismatched attempt from an explicit admin decision.

    Raises ValueError for invalid state/file conditions (mapped to 409 by
    the API) and RuntimeError for qBittorrent failures (mapped to 502).
    """
    db.initialize()

    async with db.session() as session:
        attempt = await session.get(SeedAttempt, attempt_id)
        if attempt is None:
            raise ValueError("seed attempt not found")
        if attempt.state != "mismatched":
            raise ValueError(f"seed attempt is not awaiting review (state={attempt.state})")
        torrent_hash = attempt.torrent_hash
        torrent_path = attempt.torrent_path
        library_path = attempt.library_path
        recorded_actual = attempt.actual_hashes or {}

    source = await _resolve_source()
    if source is None or not torrent_hash:
        raise RuntimeError("Minerva source unavailable or torrent missing")
    qb = source.qbittorrent

    if action == "separate":
        if not await qb.resume_torrent(torrent_hash):
            raise RuntimeError("qBittorrent refused to resume torrent")
        await _update_attempt(attempt_id, state="separated")
    elif action == "abort":
        try:
            await qb.pause_torrent(torrent_hash)
        finally:
            await qb.delete_torrent(torrent_hash, delete_files=True)
        await _update_attempt(attempt_id, state="aborted")
    elif action == "replace":
        if not torrent_path or not Path(torrent_path).is_file():
            raise ValueError("torrent file no longer present; cannot replace")
        if not library_path:
            raise ValueError("library path missing on seed attempt")

        # Re-verify the file is unchanged since review before overwriting.
        from rommie.downloads.archive import maybe_extract_rom

        settings = get_settings()
        expected = _normalized_hashes(recorded_actual)
        extracted = await maybe_extract_rom(
            Path(torrent_path),
            Path(settings.downloads.staging_path) / f"seed-{attempt_id}" / "confirm",
            expected,
        )
        algos = list(expected.keys()) or list(_ALL_HASH_ALGOS)
        actual = calculate_hashes(extracted, algos)
        if recorded_actual and actual != recorded_actual:
            raise ValueError("torrent file changed since review; refusing to overwrite")

        _replace_library_with_torrent_file(Path(library_path), Path(torrent_path))
        await _trigger_rescan_best_effort()
        if not await qb.resume_torrent(torrent_hash):
            raise RuntimeError("replaced library file but qBittorrent refused to resume")
        await _update_attempt(attempt_id, state="linked", actual_hashes=actual)
    else:  # pragma: no cover - validated by API Literal
        raise ValueError(f"unknown action: {action}")

    async with db.session() as session:
        attempt = await session.get(SeedAttempt, attempt_id)
        assert attempt is not None
        await session.refresh(attempt)
        return attempt


_INFOHASH_RE = re.compile(r"xt=urn:btih:([a-zA-Z0-9]+)")


def _infohash_from_magnet(magnet: str) -> str | None:
    match = _INFOHASH_RE.search(magnet)
    return match.group(1).lower() if match else None
