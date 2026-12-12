"""Archive extraction for downloaded ROMs.

LOLROMs serves ``.7z`` and Minerva mostly ``.zip`` containers whose inner
file carries the DAT hashes RomM knows. Verification must run on the
extracted ROM, so archives are unpacked to a staging subdirectory, the
matching inner file is selected (by expected hash when available), and the
caller places that file with its real extension.
"""

import asyncio
import shutil
import subprocess
import zipfile
from pathlib import Path

from rommie.utils.crypto import calculate_hashes
from rommie.utils.logging import get_logger
from rommie.utils.paths import validate_path

logger = get_logger(__name__)

_ARCHIVE_SUFFIXES = {".zip", ".7z"}
_MAX_EXTRACTED_BYTES = 20 * 1024 * 1024 * 1024  # 20 GiB sanity cap


def is_archive(path: str | Path) -> bool:
    return Path(path).suffix.lower() in _ARCHIVE_SUFFIXES


def destination_for_extracted(destination_path: str, extracted: Path) -> str:
    """Swap the archive extension for the inner file's extension."""
    if extracted.suffix:
        return str(Path(destination_path).with_suffix(extracted.suffix))
    return destination_path


async def maybe_extract_rom(
    staged_file: Path, dest_dir: Path, expected_hashes: dict[str, str]
) -> Path:
    """Extract an archive to dest_dir and return the selected ROM path.

    Non-archive files pass through unchanged.
    """
    staged_file = Path(staged_file)
    if not is_archive(staged_file):
        return staged_file
    return await asyncio.to_thread(_extract_sync, staged_file, Path(dest_dir), expected_hashes)


def _normalized_expected(expected_hashes: dict[str, str]) -> dict[str, str]:
    return {
        str(algo).lower(): str(value).strip().lower()
        for algo, value in (expected_hashes or {}).items()
        if value and str(value).strip()
    }


def _extract_zip(archive: Path, dest_dir: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        total = sum(info.file_size for info in zf.infolist() if not info.is_dir())
        if total > _MAX_EXTRACTED_BYTES:
            raise ValueError(f"Archive expands past {_MAX_EXTRACTED_BYTES} bytes; refusing")
        zf.extractall(dest_dir)  # stdlib sanitizes absolute/traversal members


def _seven_zip_listing_size(archive: Path) -> int:
    """Best-effort total uncompressed size via `7z l -slt`."""
    result = subprocess.run(
        [shutil.which("7z") or "7z", "l", "-slt", str(archive)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    total = 0
    for line in result.stdout.splitlines():
        if line.startswith("Size = "):
            try:
                total += int(line.split("=", 1)[1].strip())
            except ValueError:
                continue
    return total


def _extract_7z(archive: Path, dest_dir: Path) -> None:
    binary = shutil.which("7z")
    if binary is None:
        raise RuntimeError("7z binary not available to extract .7z archive")
    if _seven_zip_listing_size(archive) > _MAX_EXTRACTED_BYTES:
        raise ValueError(f"Archive expands past {_MAX_EXTRACTED_BYTES} bytes; refusing")
    result = subprocess.run(
        [binary, "x", "-y", f"-o{dest_dir}", str(archive)],
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"7z extraction failed: {result.stderr.strip()[-500:]}")


def _extract_sync(archive: Path, dest_dir: Path, expected_hashes: dict[str, str]) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)

    if archive.suffix.lower() == ".zip":
        _extract_zip(archive, dest_dir)
    else:
        _extract_7z(archive, dest_dir)

    candidates = sorted(p for p in dest_dir.rglob("*") if p.is_file())
    if not candidates:
        raise ValueError("Archive contains no files")

    total_size = sum(p.stat().st_size for p in candidates)
    oversized = total_size > _MAX_EXTRACTED_BYTES

    expected = _normalized_expected(expected_hashes)
    chosen: Path | None = None
    if expected:
        for candidate in candidates:
            hashes = calculate_hashes(candidate, list(expected.keys()))
            if any(hashes.get(algo) == value for algo, value in expected.items()):
                chosen = candidate
                break
        if chosen is None:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise ValueError("No file in archive matches the expected hashes")
    elif len(candidates) == 1:
        chosen = candidates[0]
    else:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError(
            f"Archive contains {len(candidates)} files and no expected hashes to select one"
        )

    if oversized:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError(f"Extracted archive exceeds {_MAX_EXTRACTED_BYTES} bytes; refusing")

    # Confine the result to the extraction directory and drop the rest.
    confined = validate_path(chosen, allowed_bases=[dest_dir])
    for candidate in candidates:
        if candidate != chosen:
            candidate.unlink(missing_ok=True)

    logger.info("Extracted ROM from archive", archive=str(archive), file=str(confined))
    return Path(confined)
