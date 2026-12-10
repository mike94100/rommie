"""Download queue management."""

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
    return {
        str(algo).lower(): str(value).strip().lower()
        for algo, value in (hashes or {}).items()
        if value and str(value).strip()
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
) -> DownloadPlan:
    """Build the download plan for one source search result.

    Hashes come from the source result, falling back to the request's
    hashes; with neither, raises ValueError (fail fast — unverified files
    must never be placed). Destination is DAT-named under
    ``<library>/<console>/`` and validated against the library/staging bases.
    """
    settings = settings or get_settings()
    download_url = url or result.download_url
    if not download_url:
        raise ValueError("Source result has no download URL")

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


async def enqueue_approved_request(session: AsyncSession, request: DownloadRequest) -> DownloadJob:
    """Create a DownloadJob for a newly approved request and enqueue it.

    Resolution failures (no enabled source, source has no result, no
    hashes, broker unavailable) still produce a FAILED job row so admins
    can see why nothing is downloading; they never raise to the caller.
    """
    settings = get_settings()
    registry = get_source_registry()
    await registry.initialize(session)

    candidates: list[BaseSource] = []
    if request.source_id:
        requested = registry.get_source(request.source_id)
        if requested is not None and requested.enabled:
            candidates = [requested]
    else:
        candidates = registry.get_enabled_sources()

    plan: DownloadPlan | None = None
    chosen_source_id = request.source_id or ""
    last_error = ""
    for candidate in candidates:
        try:
            results = await candidate.search(
                request.game_name,
                request.game_console,
                request.game_hashes or {},
            )
            result = next((item for item in results if item.download_url), None)
            if result is None:
                last_error = f"Source {candidate.source_id} returned no downloadable result"
                continue
            resolved_url = await candidate.get_download_url(result)
            plan = build_download_plan(
                request, result, candidate.source_type, url=resolved_url, settings=settings
            )
            chosen_source_id = candidate.source_id
            break
        except Exception as e:
            last_error = str(e)
            logger.warning(
                "Source could not resolve a download",
                source_id=candidate.source_id,
                request_id=str(request.id),
                error=str(e),
            )
            continue

    staging_fallback = str(Path(settings.downloads.staging_path) / str(request.id))
    if plan is None:
        job = DownloadJob(
            request_id=request.id,
            source=candidates[0].source_type if candidates else "http",
            url="",
            destination_path=str(Path(settings.romm.library_path)),
            staging_path=staging_fallback,
            status="FAILED",
            expected_hashes=_non_empty_hashes(request.game_hashes),
            error_message=last_error or "No enabled download source is configured",
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
        return job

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

    # The torrent task resolves its source via request.source_id.
    if chosen_source_id:
        request.source_id = chosen_source_id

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
    await session.commit()
    await session.refresh(job)
    return job
