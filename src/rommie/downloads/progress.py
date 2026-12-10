"""Download progress tracking with SSE support."""

import asyncio
import contextlib
import json
from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from rommie.config import get_settings


@dataclass
class ProgressUpdate:
    """Progress update for a download job."""

    job_id: UUID
    progress: int  # 0-100
    status: str
    bytes_downloaded: int
    total_bytes: int
    speed_bps: float | None = None
    eta_seconds: int | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


class ProgressTracker:
    """Tracks download progress and provides SSE streams."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._subscribers: dict[UUID, list[asyncio.Queue]] = defaultdict(list)
        self._latest: dict[UUID, ProgressUpdate] = {}

    async def update(
        self,
        job_id: UUID,
        progress: int,
        status: str,
        bytes_downloaded: int,
        total_bytes: int,
        speed_bps: float | None = None,
        eta_seconds: int | None = None,
    ) -> None:
        """Update progress for a job."""
        update = ProgressUpdate(
            job_id=job_id,
            progress=progress,
            status=status,
            bytes_downloaded=bytes_downloaded,
            total_bytes=total_bytes,
            speed_bps=speed_bps,
            eta_seconds=eta_seconds,
        )

        self._latest[job_id] = update

        # Notify subscribers
        for queue in self._subscribers.get(job_id, []):
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(update)

    async def subscribe(self, job_id: UUID) -> asyncio.Queue[ProgressUpdate]:
        """Subscribe to progress updates for a job."""
        queue: asyncio.Queue[ProgressUpdate] = asyncio.Queue(maxsize=100)
        self._subscribers[job_id].append(queue)

        # Send latest update immediately
        if job_id in self._latest:
            await queue.put(self._latest[job_id])

        return queue

    async def unsubscribe(self, job_id: UUID, queue: asyncio.Queue[ProgressUpdate]) -> None:
        """Unsubscribe from progress updates."""
        if job_id in self._subscribers:
            with contextlib.suppress(ValueError):
                self._subscribers[job_id].remove(queue)

    def get_latest(self, job_id: UUID) -> ProgressUpdate | None:
        """Get latest progress update."""
        return self._latest.get(job_id)

    async def sse_stream(self, job_id: UUID) -> AsyncIterator[str]:
        """Generate Server-Sent Events stream for a job."""
        queue = await self.subscribe(job_id)

        try:
            # Send initial event
            if job_id in self._latest:
                yield self._format_sse(self._latest[job_id])

            while True:
                update = await queue.get()
                yield self._format_sse(update)

                # Stop on completion
                if update.status in ("COMPLETED", "FAILED"):
                    break
        finally:
            await self.unsubscribe(job_id, queue)

    def _format_sse(self, update: ProgressUpdate) -> str:
        """Format progress update as SSE."""
        data = {
            "job_id": str(update.job_id),
            "progress": update.progress,
            "status": update.status,
            "bytes_downloaded": update.bytes_downloaded,
            "total_bytes": update.total_bytes,
            "speed_bps": update.speed_bps,
            "eta_seconds": update.eta_seconds,
            "timestamp": update.timestamp.isoformat(),
        }
        return f"data: {json.dumps(data)}\n\n"


# Global progress tracker
_progress_tracker: ProgressTracker | None = None


def get_progress_tracker() -> ProgressTracker:
    """Get global progress tracker."""
    global _progress_tracker
    if _progress_tracker is None:
        _progress_tracker = ProgressTracker()
    return _progress_tracker
