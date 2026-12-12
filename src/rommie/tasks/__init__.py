"""Celery tasks package."""

from rommie.tasks.backup import pg_backup_task
from rommie.tasks.cleanup import (
    cleanup_expired_search_cache_task,
    cleanup_expired_sessions_task,
)
from rommie.tasks.downloads import download_http_task, download_torrent_task
from rommie.tasks.notifications import send_notification_task
from rommie.tasks.romm_sync import (
    romm_event_driven_sync_task,
    romm_full_sync_task,
    romm_incremental_sync_task,
)
from rommie.tasks.seed import seed_attempt_task
from rommie.tasks.source_health import check_all_sources_task, check_source_health_task

__all__ = [
    "download_http_task",
    "download_torrent_task",
    "romm_full_sync_task",
    "romm_incremental_sync_task",
    "romm_event_driven_sync_task",
    "check_all_sources_task",
    "check_source_health_task",
    "send_notification_task",
    "cleanup_expired_sessions_task",
    "cleanup_expired_search_cache_task",
    "pg_backup_task",
    "seed_attempt_task",
]
