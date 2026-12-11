"""Cleanup Celery tasks."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete

from rommie.auth.session import cleanup_expired_sessions
from rommie.celery_app import celery_app
from rommie.database import db
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


def _cutoff(days: int, now: datetime | None = None) -> datetime:
    """Cutoff ``days`` before ``now`` (month-boundary safe)."""
    return (now or datetime.now(UTC)) - timedelta(days=days)


@celery_app.task
def cleanup_expired_sessions_task() -> dict:
    """Clean up expired sessions."""
    return asyncio.run(_cleanup_expired_sessions_async())


async def _cleanup_expired_sessions_async() -> dict:
    db.initialize()

    async with db.session() as session:
        count = await cleanup_expired_sessions(session)

        logger.info("Expired sessions cleaned up", count=count)
        return {"cleaned": count}


@celery_app.task
def cleanup_expired_search_cache_task() -> dict:
    """Clean up expired search cache entries."""
    return asyncio.run(_cleanup_expired_search_cache_async())


async def _cleanup_expired_search_cache_async() -> dict:
    """Delete Valkey cache keys without a TTL (legacy keys).

    Current keys are written with setex (TTL) and expire on their own; this
    sweep only removes keys that would otherwise live forever.
    """
    from rommie.search.cache import SearchCacheManager

    cache = SearchCacheManager()
    deleted = 0
    try:
        async for key in cache.client.scan_iter(match=f"{cache.key_prefix}*"):
            if await cache.client.ttl(key) == -1:
                await cache.client.delete(key)
                deleted += 1
    finally:
        await cache.close()

    logger.info("Expired search cache cleaned up", valkey_cleaned=deleted)
    return {"valkey_cleaned": deleted}


@celery_app.task
def cleanup_old_download_jobs_task(days: int = 30) -> dict:
    """Clean up old completed/failed download jobs."""
    return asyncio.run(_cleanup_old_download_jobs_async(days))


async def _cleanup_old_download_jobs_async(days: int) -> dict:
    db.initialize()
    cutoff = _cutoff(days)

    async with db.session() as session:
        from rommie.models.download import DownloadJob

        result = cast(
            CursorResult[Any],
            await session.execute(
                delete(DownloadJob).where(
                    DownloadJob.status.in_(["COMPLETED", "FAILED"]),
                    DownloadJob.completed_at < cutoff,
                )
            ),
        )
        count = int(result.rowcount or 0)
        await session.commit()

        logger.info("Old download jobs cleaned up", count=count, days=days)
        return {"cleaned": count}


@celery_app.task
def cleanup_old_notifications_task(days: int = 90) -> dict:
    """Clean up old notification logs."""
    return asyncio.run(_cleanup_old_notifications_async(days))


async def _cleanup_old_notifications_async(days: int) -> dict:
    db.initialize()
    cutoff = _cutoff(days)

    async with db.session() as session:
        from rommie.models.notification import NotificationLog

        result = cast(
            CursorResult[Any],
            await session.execute(
                delete(NotificationLog).where(
                    NotificationLog.created_at < cutoff,
                )
            ),
        )
        count = int(result.rowcount or 0)
        await session.commit()

        logger.info("Old notifications cleaned up", count=count, days=days)
        return {"cleaned": count}
