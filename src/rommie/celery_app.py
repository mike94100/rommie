"""Celery application configuration for Rommie."""

import re
from datetime import timedelta
from typing import Any

from celery import Celery
from celery.schedules import crontab

from rommie.config import get_settings

settings = get_settings()

_CRON_FIELD_RE = re.compile(r"^[\d\*\/,-]+$")


def _crontab_from_expression(expression: str) -> crontab:
    """Parse a 5-field cron expression (``minute hour dom month dow``) for Celery beat.

    Supports ``*``, steps (``*/6``), ranges (``1-5``), lists (``1,15``) and plain
    numbers. Raises ``ValueError`` on anything else so callers can fall back.
    """
    fields = expression.split()
    if len(fields) != 5 or not all(_CRON_FIELD_RE.match(field) for field in fields):
        raise ValueError(f"Invalid cron expression: {expression!r}")
    minute, hour, day_of_month, month_of_year, day_of_week = fields
    return crontab(
        minute=minute,
        hour=hour,
        day_of_week=day_of_week,
        day_of_month=day_of_month,
        month_of_year=month_of_year,
    )


def _schedule_from_value(value: Any) -> Any:
    """Convert a config beat-schedule value (seconds or cron string) to a Celery schedule."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return timedelta(seconds=value)
    if isinstance(value, str):
        try:
            return timedelta(seconds=float(value))
        except ValueError:
            return _crontab_from_expression(value)
    raise ValueError(f"Unsupported beat schedule value: {value!r}")


def _build_beat_schedule() -> dict[str, Any]:
    """Default beat schedule, with user entries from ``celery.beat_schedule`` config overlaid.

    Config entries look like ``{"task": "rommie.tasks....", "schedule": 3600}``
    (seconds) or ``{"task": "...", "schedule": "0 3 * * *"}`` (cron). The RomM
    full-sync entry follows ``romm.sync_cron`` unless overridden by name.
    """
    try:
        full_sync_schedule: Any = _crontab_from_expression(settings.romm.sync_cron)
    except ValueError:
        full_sync_schedule = crontab(hour=3, minute=0)

    schedule: dict[str, Any] = {
        # RomM full sync (daily 03:00 by default; see romm.sync_cron)
        "romm-full-sync": {
            "task": "rommie.tasks.romm_sync.romm_full_sync_task",
            "schedule": full_sync_schedule,
            "args": ("schedule",),
        },
        # RomM incremental sync - every 6 hours
        "romm-incremental-sync": {
            "task": "rommie.tasks.romm_sync.romm_incremental_sync_task",
            "schedule": crontab(minute=0, hour="*/6"),
        },
        # Source health check - hourly
        "source-health-check": {
            "task": "rommie.tasks.source_health.check_all_sources_task",
            "schedule": crontab(minute=0),
        },
        # Session cleanup - daily at 2:30am
        "session-cleanup": {
            "task": "rommie.tasks.cleanup.cleanup_expired_sessions_task",
            "schedule": crontab(hour=2, minute=30),
        },
        # Search cache cleanup - daily at 4am
        "search-cache-cleanup": {
            "task": "rommie.tasks.cleanup.cleanup_expired_search_cache_task",
            "schedule": crontab(hour=4, minute=0),
        },
        # Old download jobs cleanup - daily at 4:30am
        "cleanup-old-download-jobs": {
            "task": "rommie.tasks.cleanup.cleanup_old_download_jobs_task",
            "schedule": crontab(hour=4, minute=30),
        },
        # Old notification logs cleanup - daily at 5am
        "cleanup-old-notifications": {
            "task": "rommie.tasks.cleanup.cleanup_old_notifications_task",
            "schedule": crontab(hour=5, minute=0),
        },
    }

    # Database backup (see [backup] config; skipped entirely when disabled)
    if settings.backup.enabled:
        try:
            backup_schedule: Any = _crontab_from_expression(settings.backup.cron)
        except ValueError:
            backup_schedule = crontab(hour=1, minute=0)
        schedule["db-backup"] = {
            "task": "rommie.tasks.backup.pg_backup_task",
            "schedule": backup_schedule,
        }

    for name, entry in settings.celery.beat_schedule.items():
        if not isinstance(entry, dict) or "task" not in entry:
            continue
        converted = dict(entry)
        if "schedule" in converted:
            try:
                converted["schedule"] = _schedule_from_value(converted["schedule"])
            except ValueError:
                continue
        schedule[name] = converted

    return schedule


# Create Celery app
celery_app = Celery("rommie")

# Configure Celery
celery_app.conf.update(
    broker_url=settings.celery.broker_url,
    result_backend=settings.celery.result_backend,
    task_serializer=settings.celery.task_serializer,
    result_serializer=settings.celery.result_serializer,
    accept_content=["json"],
    timezone=settings.celery.timezone,
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.downloads.timeout_seconds,
    task_soft_time_limit=settings.downloads.timeout_seconds - 60,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    result_expires=86400,  # 24 hours
    beat_schedule=_build_beat_schedule(),
    # Task routing
    task_routes={
        "rommie.tasks.downloads.*": {"queue": "downloads"},
        "rommie.tasks.romm_sync.*": {"queue": "romm_sync"},
        "rommie.tasks.source_health.*": {"queue": "source_health"},
        "rommie.tasks.notifications.*": {"queue": "notifications"},
        "rommie.tasks.cleanup.*": {"queue": "cleanup"},
        "rommie.tasks.backup.*": {"queue": "cleanup"},
        "rommie.tasks.seed.*": {"queue": "cleanup"},
    },
    # Worker configuration
    worker_log_format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    worker_task_log_format=(
        "%(asctime)s [%(levelname)s] %(name)s[%(task_name)s(%(task_id)s)]: %(message)s"
    ),
)

# Auto-discover tasks
celery_app.autodiscover_tasks(
    [
        "rommie.tasks.downloads",
        "rommie.tasks.romm_sync",
        "rommie.tasks.source_health",
        "rommie.tasks.notifications",
        "rommie.tasks.cleanup",
        "rommie.tasks.backup",
        "rommie.tasks.seed",
    ]
)


@celery_app.task(bind=True, ignore_result=True)
def debug_task(self: Any) -> None:
    """Debug task for testing Celery."""
