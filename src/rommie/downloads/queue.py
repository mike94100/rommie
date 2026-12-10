"""Download queue management."""

from dataclasses import dataclass
from typing import Any

from rommie.celery_app import celery_app
from rommie.config import get_settings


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
