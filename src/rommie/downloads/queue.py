"""Download queue management."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from rommie.celery_app import celery_app
from rommie.config import Settings, get_settings
from rommie.dat_naming import enforce_dat_name, get_dat_source_for_console
from rommie.models.download import DownloadJob, DownloadRequest
from rommie.sources.registry import BaseSource, SearchResult, get_source_registry
from rommie.utils.crypto import hashes_exactly_match, normalized_hashes
from rommie.utils.logging import get_logger
from rommie.utils.paths import sanitize_filename, validate_path

logger = get_logger(__name__)


@dataclass
class DownloadJobData:
    """Data for download job."""

    job_id: str
    request_id: str
    source: str  # http | torrent
    url: str
    destination_path: str
    staging_path: str
    expected_hashes: dict[str, str]


class DownloadQueue:
    """Manages download job queue via Celery."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def enqueue_http_download(self, job_data: DownloadJobData) -> str:
        """Queue HTTP download job."""
        task = celery_app.send_task(
            "rommie.tasks.downloads.download_http_task",
            args=[job_data.__dict__],
            queue="downloads",
        )
        return str(task.id)

    def enqueue_torrent_download(self, job_data: DownloadJobData) -> str:
        """Queue torrent download job."""
        task = celery_app.send_task(
            "rommie.tasks.downloads.download_torrent_task",
            args=[job_data.__dict__],
            queue="downloads",
        )
        return str(task.id)

    def cancel_job(self, task_id: str) -> bool:
        """Cancel a queued/running job."""
        celery_app.control.revoke(task_id, terminate=True)
        return True

    def get_job_status(self, task_id: str) -> dict[str, Any]:
        """Get job status."""
        result = celery_app.AsyncResult(task_id)
        return {
            "task_id": task_id,
            "status": result.status,
            "result": result.result,
            "info": result.info,
        }


def _non_empty_hashes(hashes: dict[str, str] | None) -> dict[str, str]:
    """Lowercased algo -> hash, dropping empty/blank values."""
    return normalized_hashes(hashes)


_CANDIDATE_METADATA_KEYS = ("path", "so_id", "infohash", "rom_id", "region", "file_name", "console")


def _json_safe_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Keep only candidate-relevant metadata keys with JSON-safe values."""
    safe: dict[str, Any] = {}
    for key in _CANDIDATE_METADATA_KEYS:
        if not metadata or key not in metadata:
            continue
        value = metadata[key]
        if value is None or isinstance(value, (str, int, float, bool)):
            safe[key] = value
        else:
            safe[key] = str(value)
    return safe


def _candidate_dict(source: BaseSource, result: SearchResult) -> dict[str, Any]:
    return {
        "source_id": result.source_id or source.source_id,
        "source_type": source.source_type,
        "game_name": result.game_name,
        "game_console": result.game_console,
        "download_url": result.download_url,
        "hashes": normalized_hashes(result.hashes),
        "file_size": result.file_size,
        "metadata": _json_safe_metadata(result.metadata),
    }


@dataclass
class DownloadPlan:
    """Resolved download for an approved request."""

    source_type: str  # http | torrent
    url: str
    destination_path: str
    staging_path: str
    expected_hashes: dict[str, str]
    file_size: int | None = None


def build_download_plan(
    request: DownloadRequest,
    result: SearchResult,
    source_type: str,
    *,
    url: str | None = None,
    settings: Settings | None = None,
    expected_hashes_override: dict[str, str] | None = None,
) -> DownloadPlan:
    """Build the download plan for one source search result.

    Hashes come from ``expected_hashes_override`` when given (auto exact-match
    path passes the merge of request+candidate hashes), else from the source
    result, falling back to the request's hashes; with none, raises ValueError
    (fail fast — unverified files must never be placed). Destination is
    DAT-named under ``<library>/<console>/`` and validated.
    """
    settings = settings or get_settings()
    download_url = url or result.download_url
    if not download_url:
        raise ValueError("Source result has no download URL")

    if expected_hashes_override is not None:
        expected_hashes = _non_empty_hashes(expected_hashes_override)
    else:
        expected_hashes = _non_empty_hashes(result.hashes) or _non_empty_hashes(request.game_hashes)
    if not expected_hashes:
        raise ValueError(
            "No expected hashes available from source result or request; "
            "refusing to download without verification hashes"
        )

    extension = Path(urlparse(download_url).path).suffix
    region = (result.metadata or {}).get("region")
    base_name = result.game_name.strip() or request.game_name.strip()
    candidate = f"{base_name} ({region}){extension}" if region else f"{base_name}{extension}"

    if settings.dat_naming.enabled:
        dat_source = settings.dat_naming.console_overrides.get(
            request.game_console
        ) or get_dat_source_for_console(
            request.game_console, default=settings.dat_naming.default_source
        )
        dat_name = enforce_dat_name(candidate, dat_source, extension)
    else:
        dat_name = sanitize_filename(candidate)

    library_base = Path(settings.romm.library_path)
    destination = validate_path(
        library_base / sanitize_filename(request.game_console) / dat_name,
        allowed_bases=[library_base],
    )
    staging_base = Path(settings.downloads.staging_path)
    staging = validate_path(
        staging_base / str(request.id),
        allowed_bases=[staging_base],
    )

    return DownloadPlan(
        source_type=source_type,
        url=download_url,
        destination_path=str(destination),
        staging_path=str(staging),
        expected_hashes=expected_hashes,
        file_size=result.file_size,
    )


async def _create_failed_job(
    session: AsyncSession,
    request: DownloadRequest,
    settings: Settings,
    *,
    source_type: str,
    error_message: str,
) -> DownloadJob:
    """Persist a FAILED job row for a resolution/enqueue failure.

    Does not manage request.status/candidates — callers own the request
    lifecycle (e.g. park in AWAITING_SELECTION after recording the failure),
    so a parked request is never stranded by this helper's commit.
    """
    job = DownloadJob(
        request_id=request.id,
        source=source_type,
        url="",
        destination_path=str(Path(settings.romm.library_path)),
        staging_path=str(Path(settings.downloads.staging_path) / str(request.id)),
        status="FAILED",
        expected_hashes=_non_empty_hashes(request.game_hashes),
        error_message=error_message,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)
    return job


async def _enqueue_plan(
    session: AsyncSession,
    request: DownloadRequest,
    plan: DownloadPlan,
    chosen_source_id: str,
) -> DownloadJob:
    """Shared tail: QUEUED job row + Celery send + celery_task_id recording.

    ``request.source_id`` is committed BEFORE the broker publish (the
    torrent task resolves its source via request.source_id, and may start
    before this process commits again). Parked ``candidates`` are cleared
    ONLY after a successful publish, with the celery_task_id commit — on
    broker failure they stay intact for retry/manual selection.
    """
    if chosen_source_id:
        request.source_id = chosen_source_id

    job = DownloadJob(
        request_id=request.id,
        source=plan.source_type,
        url=plan.url,
        destination_path=plan.destination_path,
        staging_path=plan.staging_path,
        status="QUEUED",
        expected_hashes=plan.expected_hashes,
        total_bytes=plan.file_size or 0,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    queue = DownloadQueue()
    job_data = DownloadJobData(
        job_id=str(job.id),
        request_id=str(request.id),
        source=plan.source_type,
        url=plan.url,
        destination_path=plan.destination_path,
        staging_path=plan.staging_path,
        expected_hashes=plan.expected_hashes,
    )
    try:
        if plan.source_type == "torrent":
            task_id = queue.enqueue_torrent_download(job_data)
        else:
            task_id = queue.enqueue_http_download(job_data)
    except Exception as e:
        job.status = "FAILED"
        job.error_message = f"Failed to enqueue download: {e}"
        await session.commit()
        await session.refresh(job)
        return job

    request.celery_task_id = task_id
    request.candidates = []
    await session.commit()
    await session.refresh(job)
    return job


async def enqueue_approved_request(
    session: AsyncSession,
    request: DownloadRequest,
    *,
    preselected: SearchResult | None = None,
) -> DownloadJob | None:
    """Enqueue a download for an approved request, or park it for selection.

    Automatic election (no ``preselected``): gather up to 5 downloadable
    results per eligible source, enrich Minerva hashless candidates via
    detail pages (≤10 fetches total), and auto-enqueue ONLY the first
    candidate whose hashes exactly match the request's expected hashes.
    If none matches but candidates exist, the request is parked in
    ``AWAITING_SELECTION`` with the candidates stored (≤10) and None is
    returned. Exact matches that all fail to resolve are likewise parked,
    after recording a FAILED job row for visibility. If no candidates
    exist at all, a FAILED job is recorded (pre-C1 behaviour). Resolution
    failures never raise to the caller.

    Preselected path: the given result (manually chosen by an admin via
    select-candidate) is enqueued directly and is NOT re-gated on exact
    hash match.
    """
    settings = get_settings()
    registry = get_source_registry()
    await registry.initialize(session)

    # --- Preselected (manual selection) ---------------------------------
    if preselected is not None:
        source = registry.get_source(preselected.source_id)
        if source is None or not source.enabled:
            logger.warning(
                "Preselected source unavailable",
                source_id=preselected.source_id,
                request_id=str(request.id),
            )
            return await _create_failed_job(
                session,
                request,
                settings,
                source_type=source.source_type if source is not None else "http",
                error_message=(
                    f"Source {preselected.source_id} is not enabled or not found; "
                    "cannot enqueue selected candidate"
                ),
            )
        try:
            resolved_url = await source.get_download_url(preselected)
            plan = build_download_plan(
                request, preselected, source.source_type, url=resolved_url, settings=settings
            )
        except Exception as e:
            logger.warning(
                "Source could not resolve a download",
                source_id=source.source_id,
                request_id=str(request.id),
                error=str(e),
            )
            return await _create_failed_job(
                session,
                request,
                settings,
                source_type=source.source_type,
                error_message=str(e) or f"Source {source.source_id} could not resolve a download",
            )
        return await _enqueue_plan(session, request, plan, source.source_id)

    # --- Automatic election ----------------------------------------------
    sources: list[BaseSource] = []
    if request.source_id:
        requested = registry.get_source(request.source_id)
        if requested is not None and requested.enabled:
            sources = [requested]
    else:
        sources = registry.get_enabled_sources()

    flat: list[tuple[BaseSource, SearchResult]] = []
    last_error = ""
    for candidate in sources:
        try:
            results = await candidate.search(
                request.game_name,
                request.game_console,
                request.game_hashes or {},
            )
        except Exception as e:
            last_error = str(e)
            logger.warning(
                "Source could not resolve a download",
                source_id=candidate.source_id,
                request_id=str(request.id),
                error=str(e),
            )
            continue
        kept = [item for item in results if item.download_url][:5]
        if not kept:
            last_error = f"Source {candidate.source_id} returned no downloadable result"
            continue
        flat.extend((candidate, item) for item in kept)

    # Enrich Minerva candidates (detail pages carry ROM hashes); at most
    # 10 hashless detail fetches across the whole flat list, bounded to
    # 90s total (enrichment mutates in place, so partial progress persists).
    from rommie.sources.torrent.minerva import MinervaSource

    async def _enrich_minerva() -> None:
        budget = 10
        for candidate in sources:
            if budget <= 0:
                break
            if not isinstance(candidate, MinervaSource):
                continue
            own = [item for src, item in flat if src is candidate]
            fetchable = sum(
                1
                for item in own
                if not item.hashes and (item.metadata or {}).get("rom_id") is not None
            )
            if fetchable == 0:
                continue
            try:
                await candidate.enrich_candidate_hashes(own, limit=budget)
            except Exception as e:  # enrich swallows per-item failures; belt-and-suspenders
                logger.warning(
                    "Minerva candidate enrichment failed",
                    source_id=candidate.source_id,
                    request_id=str(request.id),
                    error=str(e),
                )
            budget -= min(fetchable, budget)

    try:
        await asyncio.wait_for(_enrich_minerva(), timeout=90)
    except TimeoutError:
        logger.warning(
            "Minerva candidate enrichment timed out; proceeding with partial hashes",
            request_id=str(request.id),
        )

    expected = request.game_hashes or {}
    exact_matches = [
        (src, item) for src, item in flat if hashes_exactly_match(item.hashes, expected)
    ]
    for candidate, result in exact_matches:
        try:
            resolved_url = await candidate.get_download_url(result)
            # Shared algos agree by election; merge both sides so every
            # available algorithm is verified by the download task.
            plan = build_download_plan(
                request,
                result,
                candidate.source_type,
                url=resolved_url,
                settings=settings,
                expected_hashes_override={**(request.game_hashes or {}), **result.hashes},
            )
        except Exception as e:
            last_error = str(e)
            logger.warning(
                "Source could not resolve a download",
                source_id=candidate.source_id,
                request_id=str(request.id),
                error=str(e),
            )
            continue
        return await _enqueue_plan(session, request, plan, candidate.source_id)

    if exact_matches:
        # Exact candidates existed but none could be resolved into a plan:
        # record the failure visibly (FAILED job), then park for manual
        # selection so an admin can retry after fixing config/source.
        await _create_failed_job(
            session,
            request,
            settings,
            source_type=sources[0].source_type if sources else "http",
            error_message=last_error or "Source could not resolve a download",
        )
        request.candidates = [_candidate_dict(src, item) for src, item in flat[:10]]
        request.status = "AWAITING_SELECTION"
        await session.commit()
        logger.info(
            "Request parked awaiting candidate selection after resolution failures",
            request_id=str(request.id),
            candidates=len(request.candidates),
        )
        return None

    if not flat:
        return await _create_failed_job(
            session,
            request,
            settings,
            source_type=sources[0].source_type if sources else "http",
            error_message=last_error or "No enabled download source is configured",
        )

    # No exact match: park with candidates for manual admin selection.
    request.candidates = [_candidate_dict(src, item) for src, item in flat[:10]]
    request.status = "AWAITING_SELECTION"
    await session.commit()
    logger.info(
        "Request parked awaiting candidate selection",
        request_id=str(request.id),
        candidates=len(request.candidates),
    )
    return None
