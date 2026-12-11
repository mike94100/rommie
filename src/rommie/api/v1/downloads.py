"""Download Job API endpoints."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse

from rommie.auth.middleware import require_admin
from rommie.config import get_settings
from rommie.database import db, get_db_session
from rommie.models.download import DownloadJob
from rommie.schemas.downloads import DownloadJobResponse

_POLL_INTERVAL_SECONDS = 1.0
_HEARTBEAT_INTERVAL_SECONDS = 15.0
_TERMINAL_STATUSES = ("COMPLETED", "FAILED")

router = APIRouter(prefix="/downloads", tags=["Downloads"])


@router.get("", response_model=list[DownloadJobResponse], summary="List download jobs")
async def list_downloads(
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> list[DownloadJobResponse]:
    """List download jobs (admin only)."""
    query = select(DownloadJob)

    if status:
        query = query.where(DownloadJob.status == status)

    query = query.order_by(DownloadJob.started_at.desc().nullslast())
    query = query.offset(offset).limit(limit)

    result = await session.execute(query)
    jobs = result.scalars().all()

    return [DownloadJobResponse.model_validate(j) for j in jobs]


@router.get("/{job_id}", response_model=DownloadJobResponse, summary="Get download job")
async def get_download(
    job_id: UUID,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> DownloadJobResponse:
    """Get download job details."""
    result = await session.execute(select(DownloadJob).where(DownloadJob.id == job_id))
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Download job not found")

    return DownloadJobResponse.model_validate(job)


@router.get("/{job_id}/progress", summary="Get download progress (SSE)")
async def download_progress(
    job_id: UUID,
    request: Request,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> EventSourceResponse:
    """Get real-time download progress via Server-Sent Events.

    Progress is polled from the DownloadJob row (written by the Celery
    worker process) rather than the in-process ProgressTracker, whose
    subscribers only ever see their own process's updates. The stream
    emits the current state immediately, closes on a terminal status or
    client disconnect, and sends heartbeat comments while unchanged.
    """
    result = await session.execute(select(DownloadJob).where(DownloadJob.id == job_id))
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Download job not found")

    max_duration = get_settings().downloads.timeout_seconds + 300

    async def event_generator() -> AsyncIterator[dict[str, Any]]:
        last_payload: str | None = None
        started_at = time.monotonic()
        last_heartbeat = started_at

        while time.monotonic() - started_at < max_duration:
            if await request.is_disconnected():
                break

            async with db.session() as poll_session:
                current = await poll_session.get(DownloadJob, job_id)
                if current is None:
                    return
                payload = {
                    "job_id": str(current.id),
                    "progress": current.progress,
                    "status": current.status,
                    "bytes_downloaded": current.bytes_downloaded,
                    "total_bytes": current.total_bytes,
                    "speed_bps": None,
                    "eta_seconds": None,
                }
                terminal = current.status in _TERMINAL_STATUSES

            encoded = json.dumps(payload)
            if encoded != last_payload:
                yield {"event": "progress", "data": encoded}
                last_payload = encoded
                last_heartbeat = time.monotonic()
            elif time.monotonic() - last_heartbeat >= _HEARTBEAT_INTERVAL_SECONDS:
                yield {"event": "heartbeat", "data": "ping"}
                last_heartbeat = time.monotonic()

            if terminal:
                break

            await asyncio.sleep(_POLL_INTERVAL_SECONDS)

    return EventSourceResponse(event_generator())
