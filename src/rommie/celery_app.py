"""Celery application configuration for Rommie."""

from celery import Celery
from celery.schedules import crontab

from rommie.config import get_settings


settings = get_settings()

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
    beat_schedule={
        # RomM full sync - daily at 3am (configurable via settings.romm.sync_cron)
        "romm-full-sync": {
            "task": "rommie.tasks.romm_sync.romm_full_sync_task",
            "schedule": crontab(hour=3, minute=0),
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
    },
    # Task routing
    task_routes={
        "rommie.tasks.downloads.*": {"queue": "downloads"},
        "rommie.tasks.romm_sync.*": {"queue": "romm_sync"},
        "rommie.tasks.source_health.*": {"queue": "source_health"},
        "rommie.tasks.notifications.*": {"queue": "notifications"},
        "rommie.tasks.cleanup.*": {"queue": "cleanup"},
    },
    # Worker configuration
    worker_log_format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    worker_task_log_format="%(asctime)s [%(levelname)s] %(name)s[%(task_name)s(%(task_id)s)]: %(message)s",
)

# Auto-discover tasks
celery_app.autodiscover_tasks([
    "rommie.tasks.downloads",
    "rommie.tasks.romm_sync",
    "rommie.tasks.source_health",
    "rommie.tasks.notifications",
    "rommie.tasks.cleanup",
])


@celery_app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Debug task for testing Celery."""
    print(f"Request: {self.request!r}")