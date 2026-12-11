"""Cleanup Celery tasks."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete

from rommie.auth.session import cleanup_expired_sessions
from rommie.celery_app import celery_app
from rommie.database import db
from rommie.models.search_cache import SearchCache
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
    db.initialize()

    async with db.session() as session:
        # Clean PostgreSQL
        result = cast(
            CursorResult[Any],
            await session.execute(
                delete(SearchCache).where(SearchCache.expires_at < datetime.now(UTC))
            ),
        )
        pg_count = int(result.rowcount or 0)
        await session.commit()

        # Clean Valkey (via SearchCacheManager)
        from rommie.search.cache import SearchCacheManager

        valkey_cache = SearchCacheManager()
        valkey_count = 0
        # Note: Valkey cleanup would need a SCAN + DEL pattern
        # This is a simplified version

        await valkey_cache.close()

        logger.info("Expired search cache cleaned up", pg_count=pg_count, valkey_count=valkey_count)
        return {"postgres_cleaned": pg_count, "valkey_cleaned": valkey_count}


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
