"""Library API endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_admin, require_auth
from rommie.celery_app import celery_app
from rommie.database import get_db_session
from rommie.models.romm_game import RomMGame
from rommie.schemas.library import (
    LibraryGameResponse,
    LibraryResponse,
    SyncRequest,
    SyncResponse,
)

router = APIRouter(prefix="/library", tags=["Library"])

_SORT_FIELDS = {
    "name": RomMGame.name,
    "console": RomMGame.console,
    "release_date": RomMGame.release_date,
    "file_size": RomMGame.file_size,
    "created_at": RomMGame.created_at,
    "updated_at": RomMGame.updated_at,
}


@router.get("", response_model=LibraryResponse, summary="Get RomM library")
async def get_library(
    console: str | None = Query(None, description="Filter by console"),
    region: str | None = Query(None, description="Filter by region"),
    genre: str | None = Query(None, description="Filter by genre"),
    search: str | None = Query(None, description="Search in name"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    sort: str = Query("name", description="Sort field"),
    order: str = Query("asc", description="Sort order: asc|desc"),
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> LibraryResponse:
    """Get paginated RomM library."""
    query = select(RomMGame)

    # Filters
    if console:
        query = query.where(RomMGame.console.ilike(f"%{console}%"))
    if region:
        query = query.where(RomMGame.region.ilike(f"%{region}%"))
    if genre:
        # @> is Postgres/JSONB-only (prod); fall back to text match elsewhere
        # (SQLite dev/tests store the JSON array as text).
        if session.get_bind().dialect.name == "postgresql":
            query = query.where(RomMGame.genre.op("@>")([genre]))
        else:
            query = query.where(cast(RomMGame.genre, String).ilike(f"%{genre}%"))
    if search:
        query = query.where(RomMGame.name.ilike(f"%{search}%"))

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query) or 0

    # Sort (allowlisted — arbitrary attributes are a 422, not a 500)
    sort_field = _SORT_FIELDS.get(sort)
    if sort_field is None:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid sort field '{sort}'; allowed: {', '.join(sorted(_SORT_FIELDS))}",
        )
    if order == "desc":
        query = query.order_by(sort_field.desc())
    else:
        query = query.order_by(sort_field.asc())

    # Paginate
    query = query.offset(offset).limit(limit)
    result = await session.execute(query)
    games = result.scalars().all()

    return LibraryResponse(
        total=total,
        limit=limit,
        offset=offset,
        games=[
            LibraryGameResponse(
                id=g.id,
                name=g.name,
                console=g.console,
                region=g.region,
                developer=g.developer,
                publisher=g.publisher,
                release_date=g.release_date,
                genre=g.genre,
                players=g.players,
                description=g.description,
                hashes={
                    "crc32": g.crc32,
                    "md5": g.md5,
                    "sha1": g.sha1,
                    "sha256": g.sha256,
                },
                file_size=g.file_size,
                file_path=g.file_path,
                media=g.media,
                metadata_providers=g.metadata_links,
                dat_name=g.dat_name,
                dat_source=g.dat_source,
            )
            for g in games
        ],
    )


@router.get("/consoles", summary="Get unique consoles")
async def get_consoles(
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[str]:
    """Get list of unique consoles in library."""
    result = await session.execute(select(RomMGame.console).distinct().order_by(RomMGame.console))
    return [row[0] for row in result.all()]


@router.get("/genres", summary="Get unique genres")
async def get_genres(
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[str]:
    """Get list of unique genres in library."""
    result = await session.execute(select(RomMGame.genre))
    genres = set()
    for row in result.all():
        genres.update(row[0] or [])
    return sorted(genres)


@router.post("/sync", response_model=SyncResponse, summary="Trigger RomM sync")
async def trigger_sync(
    sync_request: SyncRequest,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
) -> SyncResponse:
    """Trigger RomM library sync (admin only)."""
    sync_type = sync_request.sync_type.lower()
    if sync_type in ("full", "manual"):
        task_name, args = "rommie.tasks.romm_sync.romm_full_sync_task", ["manual"]
    elif sync_type == "incremental":
        task_name, args = "rommie.tasks.romm_sync.romm_incremental_sync_task", []
    else:
        raise HTTPException(status_code=400, detail=f"Unknown sync type: {sync_request.sync_type}")

    try:
        celery_app.send_task(task_name, args=args, queue="romm_sync")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Sync queue unavailable: {e}") from e

    return SyncResponse(
        status="accepted",
        message=f"Sync ({sync_request.sync_type}) queued",
        sync_type=sync_request.sync_type,
    )


@router.post("/rescan", summary="Trigger RomM rescan")
async def trigger_rescan(
    user_data: tuple = Depends(require_admin),
) -> dict[str, Any]:
    """Trigger RomM library rescan via webhook (admin only)."""
    from rommie.romm.client import RomMClient

    client = RomMClient()
    try:
        result = await client.trigger_scan()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"RomM rescan failed: {e}") from e
    finally:
        await client.close()

    return {"status": "triggered", "romm_response": result}
