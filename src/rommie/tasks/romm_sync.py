"""RomM sync Celery tasks."""

import asyncio
from celery import shared_task
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone

from rommie.celery_app import celery_app
from rommie.database import db
from rommie.models.romm_game import RomMGame, RomMSyncLog
from rommie.romm.client import RomMClient
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=300)
def romm_full_sync_task(self, triggered_by: str = "schedule") -> dict:
    """Full RomM library sync."""
    return asyncio.run(_romm_full_sync_async(triggered_by))


async def _romm_full_sync_async(triggered_by: str) -> dict:
    db.initialize()
    
    async with db.session() as session:
        # Create sync log entry
        sync_log = RomMSyncLog(
            sync_type="full" if triggered_by == "schedule" else "manual",
            status="started",
        )
        session.add(sync_log)
        await session.commit()
        await session.refresh(sync_log)
        
        try:
            client = RomMClient()
            
            # Fetch all games from RomM
            games_added = 0
            games_updated = 0
            games_removed = 0
            
            # Get existing game IDs in our DB
            existing_result = await session.execute(select(RomMGame.id))
            existing_ids = set(row[0] for row in existing_result.all())
            
            seen_ids = set()
            
            # Paginate through RomM library
            page = 1
            page_size = 100
            
            while True:
                response = await client.get_library(page=page, limit=page_size)
                games = response.get("games", [])
                
                if not games:
                    break
                
                for game_data in games:
                    romm_id = game_data.get("id")
                    if not romm_id:
                        continue
                    
                    seen_ids.add(romm_id)
                    
                    # Check if exists
                    result = await session.execute(
                        select(RomMGame).where(RomMGame.id == romm_id)
                    )
                    existing_game = result.scalar_one_or_none()
                    
                    if existing_game:
                        # Update
                        _update_game_from_romm(existing_game, game_data)
                        games_updated += 1
                    else:
                        # Add new
                        new_game = _create_game_from_romm(game_data)
                        session.add(new_game)
                        games_added += 1
                
                page += 1
                
                # Check if we got fewer than page_size (last page)
                if len(games) < page_size:
                    break
            
            # Remove games no longer in RomM
            removed_ids = existing_ids - seen_ids
            if removed_ids:
                for rid in removed_ids:
                    result = await session.execute(
                        select(RomMGame).where(RomMGame.id == rid)
                    )
                    game = result.scalar_one_or_none()
                    if game:
                        await session.delete(game)
                        games_removed += 1
            
            await session.commit()
            
            # Update sync log
            sync_log.status = "completed"
            sync_log.games_added = games_added
            sync_log.games_updated = games_updated
            sync_log.games_removed = games_removed
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            logger.info(
                "RomM full sync completed",
                added=games_added,
                updated=games_updated,
                removed=games_removed,
            )
            
            return {
                "success": True,
                "games_added": games_added,
                "games_updated": games_updated,
                "games_removed": games_removed,
            }
            
        except Exception as e:
            logger.exception("RomM full sync failed", error=str(e))
            
            sync_log.status = "failed"
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            return {"success": False, "error": str(e)}


@celery_app.task(bind=True, max_retries=2, default_retry_delay=300)
def romm_incremental_sync_task(self) -> dict:
    """Incremental RomM library sync (only changed games)."""
    return asyncio.run(_romm_incremental_sync_async())


async def _romm_incremental_sync_async() -> dict:
    db.initialize()
    
    async with db.session() as session:
        sync_log = RomMSyncLog(
            sync_type="incremental",
            status="started",
        )
        session.add(sync_log)
        await session.commit()
        await session.refresh(sync_log)
        
        try:
            client = RomMClient()
            
            games_added = 0
            games_updated = 0
            games_removed = 0
            
            # Get last sync time
            last_sync_result = await session.execute(
                select(RomMSyncLog)
                .where(RomMSyncLog.status == "completed")
                .order_by(RomMSyncLog.completed_at.desc())
                .limit(1)
            )
            last_sync = result.scalar_one_or_none()
            
            if last_sync and last_sync.completed_at:
                # Use modified_since parameter
                # Note: RomM API needs to support this
                pass
            
            # For now, fall back to full sync
            # TODO: Implement incremental when RomM API supports it
            result = await _romm_full_sync_async("incremental")
            
            sync_log.status = "completed"
            sync_log.games_added = result.get("games_added", 0)
            sync_log.games_updated = result.get("games_updated", 0)
            sync_log.games_removed = result.get("games_removed", 0)
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            return result
            
        except Exception as e:
            logger.exception("RomM incremental sync failed", error=str(e))
            
            sync_log.status = "failed"
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            return {"success": False, "error": str(e)}


@celery_app.task(bind=True, max_retries=1, default_retry_delay=60)
def romm_event_driven_sync_task(self, game_ids: list[str]) -> dict:
    """Event-driven sync for specific games after download."""
    return asyncio.run(_romm_event_driven_sync_async(game_ids))


async def _romm_event_driven_sync_async(game_ids: list[str]) -> dict:
    db.initialize()
    
    async with db.session() as session:
        sync_log = RomMSyncLog(
            sync_type="event_driven",
            status="started",
        )
        session.add(sync_log)
        await session.commit()
        await session.refresh(sync_log)
        
        try:
            client = RomMClient()
            
            games_added = 0
            games_updated = 0
            
            for game_id in game_ids:
                try:
                    game_data = await client.get_game(game_id)
                    if not game_data:
                        continue
                    
                    result = await session.execute(
                        select(RomMGame).where(RomMGame.id == game_id)
                    )
                    existing_game = result.scalar_one_or_none()
                    
                    if existing_game:
                        _update_game_from_romm(existing_game, game_data)
                        games_updated += 1
                    else:
                        new_game = _create_game_from_romm(game_data)
                        session.add(new_game)
                        games_added += 1
                        
                except Exception as e:
                    logger.warning("Failed to sync game", game_id=game_id, error=str(e))
            
            await session.commit()
            
            sync_log.status = "completed"
            sync_log.games_added = games_added
            sync_log.games_updated = games_updated
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            return {
                "success": True,
                "games_added": games_added,
                "games_updated": games_updated,
            }
            
        except Exception as e:
            logger.exception("RomM event-driven sync failed", error=str(e))
            
            sync_log.status = "failed"
            sync_log.error_message = str(e)
            sync_log.completed_at = datetime.now(timezone.utc)
            await session.commit()
            
            return {"success": False, "error": str(e)}


def _create_game_from_romm(game_data: dict) -> RomMGame:
    """Create RomMGame from RomM API response."""
    return RomMGame(
        id=game_data.get("id"),
        name=game_data.get("name"),
        console=game_data.get("console"),
        region=game_data.get("region"),
        developer=game_data.get("developer"),
        publisher=game_data.get("publisher"),
        release_date=game_data.get("releaseDate"),
        genre=game_data.get("genre", []),
        players=game_data.get("players"),
        description=game_data.get("description"),
        crc32=game_data.get("crc32"),
        md5=game_data.get("md5"),
        sha1=game_data.get("sha1"),
        sha256=game_data.get("sha256"),
        file_size=game_data.get("fileSize", 0),
        file_path=game_data.get("filePath"),
        media=game_data.get("media", []),
        metadata_links=game_data.get("metadataLinks", {}),
        dat_name=game_data.get("datName"),
        dat_source=game_data.get("datSource"),
    )


def _update_game_from_romm(game: RomMGame, game_data: dict) -> None:
    """Update RomMGame from RomM API response."""
    game.name = game_data.get("name", game.name)
    game.console = game_data.get("console", game.console)
    game.region = game_data.get("region", game.region)
    game.developer = game_data.get("developer", game.developer)
    game.publisher = game_data.get("publisher", game.publisher)
    game.release_date = game_data.get("releaseDate", game.release_date)
    game.genre = game_data.get("genre", game.genre)
    game.players = game_data.get("players", game.players)
    game.description = game_data.get("description", game.description)
    game.crc32 = game_data.get("crc32", game.crc32)
    game.md5 = game_data.get("md5", game.md5)
    game.sha1 = game_data.get("sha1", game.sha1)
    game.sha256 = game_data.get("sha256", game.sha256)
    game.file_size = game_data.get("fileSize", game.file_size)
    game.file_path = game_data.get("filePath", game.file_path)
    game.media = game_data.get("media", game.media)
    game.metadata_links = game_data.get("metadataLinks", game.metadata_links)
    game.dat_name = game_data.get("datName", game.dat_name)
    game.dat_source = game_data.get("datSource", game.dat_source)
    game.updated_at = datetime.now(timezone.utc)


# Import at bottom to avoid circular imports
from datetime import datetime, timezone