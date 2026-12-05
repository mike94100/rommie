"""Library API endpoints."""

from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.auth.middleware import require_auth, require_admin
from rommie.models.romm_game import RomMGame
from rommie.schemas.library import (
    LibraryResponse,
    LibraryGameResponse,
    SyncRequest,
    SyncResponse,
)

router = APIRouter(tags=["Library"])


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
):
    """Get paginated RomM library."""
    query = select(RomMGame)
    
    # Filters
    if console:
        query = query.where(RomMGame.console.ilike(f"%{console}%"))
    if region:
        query = query.where(RomMGame.region.ilike(f"%{region}%"))
    if genre:
        query = query.where(RomMGame.genre.op("@>")([genre]))
    if search:
        query = query.where(RomMGame.name.ilike(f"%{search}%"))
    
    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query)
    
    # Sort
    sort_field = getattr(RomMGame, sort, RomMGame.name)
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
):
    """Get list of unique consoles in library."""
    result = await session.execute(
        select(RomMGame.console).distinct().order_by(RomMGame.console)
    )
    return [row[0] for row in result.all()]


@router.get("/genres", summary="Get unique genres")
async def get_genres(
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
):
    """Get list of unique genres in library."""
    result = await session.execute(
        select(RomMGame.genre)
    )
    genres = set()
    for row in result.all():
        genres.update(row[0] or [])
    return sorted(genres)


@router.post("/sync", response_model=SyncResponse, summary="Trigger RomM sync")
async def trigger_sync(
    sync_request: SyncRequest,
    user_data: tuple = Depends(require_admin),
    session: AsyncSession = Depends(get_db_session),
):
    """Trigger RomM library sync (admin only)."""
    # TODO: Trigger Celery task for sync
    return SyncResponse(
        status="accepted",
        message=f"Sync ({sync_request.sync_type}) queued",
        sync_type=sync_request.sync_type,
    )


@router.post("/rescan", summary="Trigger RomM rescan")
async def trigger_rescan(
    user_data: tuple = Depends(require_admin),
):
    """Trigger RomM library rescan via webhook (admin only)."""
    # TODO: Call RomM API to trigger rescan
    raise HTTPException(status_code=501, detail="Not implemented")