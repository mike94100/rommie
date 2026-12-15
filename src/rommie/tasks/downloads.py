"""Download Celery tasks."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select

from rommie.celery_app import celery_app
from rommie.config import get_settings
from rommie.database import db
from rommie.downloads.atomic import atomic_move, cleanup_staging, safe_hardlink, stage_download
from rommie.downloads.progress import get_progress_tracker
from rommie.downloads.verification import HashMismatchError, verify_download
from rommie.models.download import DownloadJob, DownloadRequest
from rommie.sources.registry import TorrentSource, get_source_registry
from rommie.utils.logging import get_logger
from rommie.utils.paths import get_file_size

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def download_http_task(self: Any, job_data: dict) -> dict:
    """Download file via HTTP."""
    return asyncio.run(_download_http_task_async(job_data, self.request.id, self))


async def _download_http_task_async(job_data: dict, task_id: str, task_self: Any) -> dict:
    """Async HTTP download implementation."""
    get_settings()
    progress = get_progress_tracker()

    job_id = UUID(job_data["job_id"])
    request_id = UUID(job_data["request_id"])
    url = job_data["url"]
    destination_path = job_data["destination_path"]
    staging_path = job_data["staging_path"]
    expected_hashes = job_data["expected_hashes"]

    # Initialize database
    db.initialize()

    async with db.session() as session:
        # Get job and request
        job_result = await session.execute(select(DownloadJob).where(DownloadJob.id == job_id))
        job = job_result.scalar_one_or_none()

        request_result = await session.execute(
            select(DownloadRequest).where(DownloadRequest.id == request_id)
        )
        request = request_result.scalar_one_or_none()

        if not job or not request:
            return {"success": False, "error": "Job or request not found"}

        # Update status
        job.status = "DOWNLOADING"
        job.started_at = datetime.now(UTC)
        await session.commit()

        await progress.update(
            job_id=job_id,
            progress=0,
            status="DOWNLOADING",
            bytes_downloaded=0,
            total_bytes=0,
        )

        try:
            # Download to staging
            filename = Path(url).name or "download"
            staged_file = await stage_download(url, staging_path, filename)

            # Archives (.7z/.zip from LOLROMs/Minerva): extract the inner ROM
            # so hash verification and DAT placement use the real file.
            from rommie.downloads.archive import destination_for_extracted, maybe_extract_rom

            extracted_file = await maybe_extract_rom(
                staged_file, Path(staging_path) / "extracted", expected_hashes
            )
            if extracted_file != staged_file:
                destination_path = destination_for_extracted(destination_path, extracted_file)
                staged_file = extracted_file

            # Get file size
            file_size = get_file_size(staged_file)
            job.total_bytes = file_size
            await session.commit()

            # Update progress
            await progress.update(
                job_id=job_id,
                progress=50,
                status="DOWNLOADING",
                bytes_downloaded=file_size,
                total_bytes=file_size,
            )

            # Verify hashes
            job.status = "VERIFYING"
            await session.commit()

            await progress.update(
                job_id=job_id,
                progress=60,
                status="VERIFYING",
                bytes_downloaded=file_size,
                total_bytes=file_size,
            )

            try:
                verification = await verify_download(str(staged_file), expected_hashes)
                job.actual_hashes = verification.actual_hashes
                job.hash_verified = True
            except HashMismatchError as e:
                job.hash_verified = False
                job.error_message = f"Hash mismatch: {e}"
                job.status = "FAILED"
                await session.commit()
                await progress.update(
                    job_id=job_id,
                    progress=0,
                    status="FAILED",
                    bytes_downloaded=file_size,
                    total_bytes=file_size,
                )
                return {"success": False, "error": "Hash verification failed"}

            # Atomic move to destination
            job.status = "MOVING"
            await session.commit()

            await progress.update(
                job_id=job_id,
                progress=90,
                status="MOVING",
                bytes_downloaded=file_size,
                total_bytes=file_size,
            )

            await atomic_move(staged_file, destination_path)

            # Update job status
            job.status = "COMPLETED"
            job.completed_at = datetime.now(UTC)
            job.progress = 100
            job.bytes_downloaded = file_size
            await session.commit()

            # Update request status
            request.status = "COMPLETED"
            request.completed_at = datetime.now(UTC)
            await session.commit()

            # Trigger event-driven RomM sync
            await _trigger_romm_sync([request.game_id] if request.game_id else [])

            # Notify progress
            await progress.update(
                job_id=job_id,
                progress=100,
                status="COMPLETED",
                bytes_downloaded=file_size,
                total_bytes=file_size,
            )

            logger.info("HTTP download completed", job_id=str(job_id), file=destination_path)

            return {"success": True, "destination": destination_path}

        except Exception as e:
            logger.exception("HTTP download failed", job_id=str(job_id), error=str(e))

            job.status = "FAILED"
            job.error_message = str(e)
            job.completed_at = datetime.now(UTC)
            await session.commit()

            request.status = "FAILED"
            request.error_message = str(e)
            await session.commit()

            await progress.update(
                job_id=job_id,
                progress=0,
                status="FAILED",
                bytes_downloaded=job.bytes_downloaded,
                total_bytes=job.total_bytes,
            )

            # Cleanup staging
            await cleanup_staging(staging_path)

            # Retry logic
            if task_self.request.retries < task_self.max_retries:
                raise task_self.retry(exc=e) from e

            return {"success": False, "error": str(e)}


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def download_torrent_task(self: Any, job_data: dict) -> dict:
    """Download file via torrent (qBittorrent)."""
    return asyncio.run(_download_torrent_task_async(job_data, self.request.id, self))


async def _download_torrent_task_async(job_data: dict, task_id: str, task_self: Any) -> dict:
    """Async torrent download implementation."""
    get_settings()
    progress = get_progress_tracker()

    job_id = UUID(job_data["job_id"])
    request_id = UUID(job_data["request_id"])
    url = job_data["url"]
    destination_path = job_data["destination_path"]
    staging_path = job_data["staging_path"]
    expected_hashes = job_data["expected_hashes"]

    db.initialize()

    async with db.session() as session:
        # Get job and request
        job_result = await session.execute(select(DownloadJob).where(DownloadJob.id == job_id))
        job = job_result.scalar_one_or_none()

        request_result = await session.execute(
            select(DownloadRequest).where(DownloadRequest.id == request_id)
        )
        request = request_result.scalar_one_or_none()

        if not job or not request:
            return {"success": False, "error": "Job or request not found"}

        # Update status
        job.status = "DOWNLOADING"
        job.started_at = datetime.now(UTC)
        await session.commit()

        try:
            # Get source registry
            if not request.source_id:
                raise Exception("Request has no associated source")

            registry = get_source_registry()
            await registry.initialize(session)
            source = registry.get_source(request.source_id)

            if not isinstance(source, TorrentSource):
                raise Exception("Source does not support torrent downloads")

            # Add to qBittorrent
            torrent_hash = await source.add_to_qbittorrent(url, request.game_name)

            # Wait for completion with progress updates
            async def progress_callback(torrent: Any) -> None:
                job.progress = int(torrent.progress * 100)
                job.bytes_downloaded = torrent.downloaded
                job.total_bytes = torrent.size
                await session.commit()

                await progress.update(
                    job_id=job_id,
                    progress=job.progress,
                    status="DOWNLOADING",
                    bytes_downloaded=torrent.downloaded,
                    total_bytes=torrent.size,
                    speed_bps=torrent.download_speed,
                    eta_seconds=torrent.eta if torrent.eta > 0 else None,
                )

            await source.wait_for_completion(torrent_hash, progress_callback)

            # Find the actual ROM file
            from rommie.sources.torrent.minerva import MinervaSource

            if isinstance(source, MinervaSource):
                torrent_info = await source.qbittorrent.get_torrent(torrent_hash)
                if torrent_info:
                    rom_file = source._get_completed_file_path(torrent_info)
                else:
                    raise Exception("Could not find completed torrent")
            else:
                raise Exception("Unknown source type")

            # Archives (.zip/.7z from Minerva sets): extract the inner ROM
            # so verification and DAT placement use the real file.
            from rommie.downloads.archive import destination_for_extracted, maybe_extract_rom

            extracted_file = await maybe_extract_rom(
                Path(rom_file), Path(staging_path) / "extracted", expected_hashes
            )
            if extracted_file != Path(rom_file):
                destination_path = destination_for_extracted(destination_path, extracted_file)
                rom_file = str(extracted_file)

            # Verify hashes
            job.status = "VERIFYING"
            await session.commit()

            await progress.update(
                job_id=job_id,
                progress=95,
                status="VERIFYING",
                bytes_downloaded=job.total_bytes,
                total_bytes=job.total_bytes,
            )

            try:
                verification = await verify_download(rom_file, expected_hashes)
                job.actual_hashes = verification.actual_hashes
                job.hash_verified = True
            except HashMismatchError as e:
                job.hash_verified = False
                job.error_message = f"Hash mismatch: {e}"
                job.status = "FAILED"
                await session.commit()
                return {"success": False, "error": "Hash verification failed"}

            # Hardlink to destination
            job.status = "MOVING"
            await session.commit()

            copied = await safe_hardlink(rom_file, destination_path)

            # Update job status
            job.status = "COMPLETED"
            job.completed_at = datetime.now(UTC)
            job.progress = 100
            await session.commit()

            # Update request status
            request.status = "COMPLETED"
            request.completed_at = datetime.now(UTC)
            await session.commit()

            # Trigger event-driven RomM sync
            await _trigger_romm_sync([request.game_id] if request.game_id else [])

            await progress.update(
                job_id=job_id,
                progress=100,
                status="COMPLETED",
                bytes_downloaded=job.total_bytes,
                total_bytes=job.total_bytes,
            )

            logger.info(
                "Torrent download completed",
                job_id=str(job_id),
                file=destination_path,
                hardlink=copied,
            )

            return {"success": True, "destination": destination_path, "hardlink": copied}

        except Exception as e:
            logger.exception("Torrent download failed", job_id=str(job_id), error=str(e))

            job.status = "FAILED"
            job.error_message = str(e)
            job.completed_at = datetime.now(UTC)
            await session.commit()

            request.status = "FAILED"
            request.error_message = str(e)
            await session.commit()

            await progress.update(
                job_id=job_id,
                progress=0,
                status="FAILED",
                bytes_downloaded=job.bytes_downloaded,
                total_bytes=job.total_bytes,
            )

            if task_self.request.retries < task_self.max_retries:
                raise task_self.retry(exc=e) from e

            return {"success": False, "error": str(e)}


async def _trigger_romm_sync(game_ids: list[str]) -> None:
    """Trigger event-driven RomM sync for new games."""
    if not game_ids:
        return

    from rommie.celery_app import celery_app

    celery_app.send_task(
        "rommie.tasks.romm_sync.romm_event_driven_sync_task",
        args=[game_ids],
        queue="romm_sync",
    )
