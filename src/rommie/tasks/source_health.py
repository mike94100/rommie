"""Source health check Celery tasks."""

import asyncio
from datetime import UTC, datetime

from rommie.celery_app import celery_app
from rommie.database import db
from rommie.models.download import DownloadSource
from rommie.sources.registry import get_source_registry
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


@celery_app.task
def check_all_sources_task() -> dict:
    """Check health of all enabled sources."""
    return asyncio.run(_check_all_sources_async())


async def _check_all_sources_async() -> dict:
    db.initialize()

    async with db.session() as session:
        from sqlalchemy import select

        result = await session.execute(select(DownloadSource).where(DownloadSource.enabled))
        sources = result.scalars().all()

        results = {}
        for source in sources:
            try:
                # Call the async impl directly: check_source_health_task is a
                # sync Celery wrapper (asyncio.run) and cannot be awaited
                # from inside a running event loop.
                health = await _check_source_health_async(source.id)
                results[source.id] = health
            except Exception as e:
                logger.error("Health check failed", source_id=source.id, error=str(e))
                results[source.id] = {"success": False, "error": str(e)}

        return results


@celery_app.task
def check_source_health_task(source_id: str) -> dict:
    """Check health of a specific source."""
    return asyncio.run(_check_source_health_async(source_id))


async def _check_source_health_async(source_id: str) -> dict:
    db.initialize()

    async with db.session() as session:
        from sqlalchemy import select

        result = await session.execute(select(DownloadSource).where(DownloadSource.id == source_id))
        source_model = result.scalar_one_or_none()

        if not source_model:
            return {"success": False, "error": "Source not found"}

        # Get source instance from registry
        registry = get_source_registry()
        await registry.initialize(session)

        source = registry.get_source(source_id)

        if not source:
            # Create source instance
            if source_id == "lolroms":
                from rommie.sources.http.lolroms import LOLROMsSource

                source = LOLROMsSource(source_model)
            elif source_id == "minerva":
                from rommie.sources.torrent.minerva import MinervaSource

                source = MinervaSource(source_model)
            else:
                return {"success": False, "error": "Unknown source type"}

        try:
            health_result = await source.test_connectivity()

            # Update model
            source_model.last_checked = datetime.now(UTC)
            source_model.health_status = "healthy" if health_result.success else "degraded"
            await session.commit()

            return {
                "success": health_result.success,
                "message": health_result.message,
                "latency_ms": health_result.latency_ms,
            }

        except Exception as e:
            logger.error("Source health check failed", source_id=source_id, error=str(e))

            source_model.last_checked = datetime.now(UTC)
            source_model.health_status = "down"
            await session.commit()

            return {"success": False, "error": str(e)}
