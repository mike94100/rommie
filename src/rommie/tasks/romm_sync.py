"""RomM sync Celery tasks."""

import asyncio
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from rommie.celery_app import celery_app
from rommie.database import db
from rommie.models.romm_game import RomMGame, RomMSyncLog
from rommie.romm.client import RomMClient
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=300)
def romm_full_sync_task(self: Any, triggered_by: str = "schedule") -> dict:
    """Full RomM library sync."""
    return asyncio.run(_romm_full_sync_async(triggered_by))


def _plan_deletions(existing_ids: set, seen_ids: set) -> set:
    """Decide which mirrored games are gone from RomM — safely.

    Raises RuntimeError (aborting the sync, no deletions committed) when the
    RomM response looks empty or implausibly different from the mirror:
    either nothing was seen while rows exist, or more than half (and >10)
    of existing rows would be deleted. A mis-shaped/short RomM response
    must never mass-delete the local mirror.
    """
    removed = set(existing_ids) - set(seen_ids)
    if existing_ids and not seen_ids:
        raise RuntimeError(
            "RomM returned no games but mirror is non-empty; aborting sync without deletions"
        )
    if len(removed) > max(10, len(existing_ids) // 2):
        raise RuntimeError(
            f"Refusing mass deletion: {len(removed)}/{len(existing_ids)} mirrored games "
            "missing from RomM response; aborting sync without deletions"
        )
    return removed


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
        sync_log_id = sync_log.id

        client: RomMClient | None = None
        try:
            client = RomMClient()

            # Fetch all games from RomM
            games_added = 0
            games_updated = 0
            games_removed = 0

            # Get existing game IDs in our DB
            existing_result = await session.execute(select(RomMGame.id))
            existing_ids = {row[0] for row in existing_result.all()}

            seen_ids = set()

            # Paginate through RomM library
            page = 1
            page_size = 100

            while True:
                response = await client.get_library(page=page, limit=page_size)
                games = response.get("games")
                if not isinstance(games, list):
                    raise RuntimeError(
                        f"Unexpected RomM library response on page {page}: missing 'games' list"
                    )

                if not games:
                    break

                for game_data in games:
                    romm_id = game_data.get("id")
                    if not romm_id:
                        continue

                    seen_ids.add(romm_id)

                    # Check if exists
                    result = await session.execute(select(RomMGame).where(RomMGame.id == romm_id))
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

            # Remove games no longer in RomM (guarded against empty/implausible
            # responses — raises without committing any deletions)
            removed_ids = _plan_deletions(existing_ids, seen_ids)
            if removed_ids:
                for rid in removed_ids:
                    result = await session.execute(select(RomMGame).where(RomMGame.id == rid))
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
            sync_log.completed_at = datetime.now(UTC)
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

            # Roll back any partial upserts/deletes, then record the failure
            # on a freshly loaded log row (committing on the dirty session
            # would re-raise the original integrity error).
            await session.rollback()
            failed_log = await session.get(RomMSyncLog, sync_log_id)
            if failed_log is not None:
                failed_log.status = "failed"
                failed_log.error_message = str(e)
                failed_log.completed_at = datetime.now(UTC)
                await session.commit()

            return {"success": False, "error": str(e)}
        finally:
            if client is not None:
                await client.close()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=300)
def romm_incremental_sync_task(self: Any) -> dict:
    """Incremental RomM library sync (only changed games)."""
    return asyncio.run(_romm_incremental_sync_async())


def _payload_timestamp(game_data: dict) -> datetime | None:
    """Best-effort parse of a RomM payload's updated timestamp, if it carries one."""
    for key in ("updatedAt", "updated_at", "modifiedAt", "modified_at"):
        value = game_data.get(key)
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=UTC)
        if isinstance(value, str) and value:
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                continue
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


async def _romm_incremental_sync_async() -> dict:
    """Incremental sync: upsert changed games without deleting anything.

    RomM's library endpoint has no ``modified_since`` filter, so this pages
    through the library like a full sync but only writes games whose payload
    timestamp is newer than the last completed sync (when the payload carries
    one). Deletions are deliberately not inferred — that remains the full
    sync's job. If payloads carry no timestamp, every game is upserted.
    """
    db.initialize()

    async with db.session() as session:
        last_sync_result = await session.execute(
            select(RomMSyncLog)
            .where(RomMSyncLog.status == "completed")
            .order_by(RomMSyncLog.completed_at.desc())
            .limit(1)
        )
        last_sync = last_sync_result.scalar_one_or_none()
        since = last_sync.completed_at if last_sync else None
        if since is not None and since.tzinfo is None:
            since = since.replace(tzinfo=UTC)

        sync_log = RomMSyncLog(sync_type="incremental", status="started")
        session.add(sync_log)
        await session.commit()
        await session.refresh(sync_log)
        sync_log_id = sync_log.id

        client = RomMClient()
        try:
            games_added = 0
            games_updated = 0
            games_skipped = 0

            page = 1
            page_size = 100
            while True:
                response = await client.get_library(page=page, limit=page_size)
                games = response.get("games")
                if not isinstance(games, list):
                    raise RuntimeError(
                        f"Unexpected RomM library response on page {page}: missing 'games' list"
                    )
                if not games:
                    break

                for game_data in games:
                    romm_id = game_data.get("id")
                    if not romm_id:
                        continue

                    changed_at = _payload_timestamp(game_data)
                    if since is not None and changed_at is not None and changed_at <= since:
                        games_skipped += 1
                        continue

                    result = await session.execute(select(RomMGame).where(RomMGame.id == romm_id))
                    existing_game = result.scalar_one_or_none()
                    if existing_game:
                        _update_game_from_romm(existing_game, game_data)
                        games_updated += 1
                    else:
                        session.add(_create_game_from_romm(game_data))
                        games_added += 1

                if len(games) < page_size:
                    break
                page += 1

            await session.commit()

            sync_log.status = "completed"
            sync_log.games_added = games_added
            sync_log.games_updated = games_updated
            sync_log.games_removed = 0
            sync_log.completed_at = datetime.now(UTC)
            await session.commit()

            logger.info(
                "RomM incremental sync completed",
                added=games_added,
                updated=games_updated,
                skipped=games_skipped,
                since=since.isoformat() if since else None,
            )
            return {
                "success": True,
                "games_added": games_added,
                "games_updated": games_updated,
                "games_removed": 0,
                "games_skipped": games_skipped,
            }

        except Exception as e:
            logger.exception("RomM incremental sync failed", error=str(e))

            await session.rollback()
            failed_log = await session.get(RomMSyncLog, sync_log_id)
            if failed_log is not None:
                failed_log.status = "failed"
                failed_log.error_message = str(e)
                failed_log.completed_at = datetime.now(UTC)
                await session.commit()

            return {"success": False, "error": str(e)}
        finally:
            await client.close()


@celery_app.task(bind=True, max_retries=1, default_retry_delay=60)
def romm_event_driven_sync_task(self: Any, game_ids: list[str]) -> dict:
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

                    result = await session.execute(select(RomMGame).where(RomMGame.id == game_id))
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
            sync_log.completed_at = datetime.now(UTC)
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
            sync_log.completed_at = datetime.now(UTC)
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
    game.updated_at = datetime.now(UTC)


# Import at bottom to avoid circular imports
