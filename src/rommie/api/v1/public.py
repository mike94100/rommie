"""Public API endpoints (no authentication required)."""

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.models.romm_game import RomMGame
from rommie.schemas.public import (
    PublicConfigResponse,
    SearchResponse,
    GameDetailResponse,
)

router = APIRouter(tags=["Public"])


@router.get("/config/public", response_model=PublicConfigResponse, summary="Public configuration")
async def get_public_config():
    """Get public configuration (enabled sources, features)."""
    settings = get_settings()
    
    enabled_sources = []
    if settings.sources.lolroms.enabled:
        enabled_sources.append({
            "id": "lolroms",
            "name": "LOLROMs",
            "type": "http",
        })
    if settings.sources.minerva.enabled:
        enabled_sources.append({
            "id": "minerva",
            "name": "Minerva Archive",
            "type": "torrent",
        })
    
    return PublicConfigResponse(
        app_name=settings.app.name,
        auth_mode=settings.auth.mode,
        enabled_sources=enabled_sources,
        search_providers=["playmatch", "hasheous"] if settings.search.playmatch_api_key or settings.search.hasheous_api_key else [],
        max_concurrent_downloads=settings.downloads.max_concurrent,
    )


@router.get("/search", response_model=SearchResponse, summary="Search games")
async def search_games(
    q: str = Query(..., min_length=1, description="Search query"),
    console: str | None = Query(None, description="Filter by console/platform"),
    limit: int = Query(20, ge=1, le=100, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    session: AsyncSession = Depends(get_db_session),
):
    """Search for games across RomM library and external APIs."""
    # TODO: Implement unified search with Playmatch/Hasheous
    # For now, search local RomM cache
    
    query = select(RomMGame).where(RomMGame.name.ilike(f"%{q}%"))
    
    if console:
        query = query.where(RomMGame.console.ilike(f"%{console}%"))
    
    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query)
    
    # Get paginated results
    query = query.offset(offset).limit(limit).order_by(RomMGame.name)
    result = await session.execute(query)
    games = result.scalars().all()
    
    return SearchResponse(
        query=q,
        console=console,
        total=total,
        limit=limit,
        offset=offset,
        results=[
            {
                "id": g.id,
                "name": g.name,
                "console": g.console,
                "region": g.region,
                "developer": g.developer,
                "publisher": g.publisher,
                "release_date": g.release_date,
                "genre": g.genre,
                "players": g.players,
                "description": g.description,
                "hashes": {
                    "crc32": g.crc32,
                    "md5": g.md5,
                    "sha1": g.sha1,
                    "sha256": g.sha256,
                },
                "file_size": g.file_size,
                "file_path": g.file_path,
                "media": g.media,
                "metadata_providers": g.metadata_links,
                "dat_name": g.dat_name,
                "dat_source": g.dat_source,
            }
            for g in games
        ],
    )


@router.get("/games/{game_id}", response_model=GameDetailResponse, summary="Get game details")
async def get_game(
    game_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    """Get detailed game information including metadata provider links."""
    result = await session.execute(
        select(RomMGame).where(RomMGame.id == game_id)
    )
    game = result.scalar_one_or_none()
    
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    return GameDetailResponse(
        id=game.id,
        name=game.name,
        console=game.console,
        region=game.region,
        developer=game.developer,
        publisher=game.publisher,
        release_date=game.release_date,
        genre=game.genre,
        players=game.players,
        description=game.description,
        hashes={
            "crc32": game.crc32,
            "md5": game.md5,
            "sha1": game.sha1,
            "sha256": game.sha256,
        },
        file_size=game.file_size,
        file_path=game.file_path,
        media=game.media,
        metadata_providers=game.metadata_links,
        dat_name=game.dat_name,
        dat_source=game.dat_source,
        last_synced=game.last_synced,
    )


@router.get("/games/{game_id}/art", summary="Get game cover art")
async def get_game_art(
    game_id: str,
    type: str = Query("cover", description="Art type: cover, screenshot, etc."),
    session: AsyncSession = Depends(get_db_session),
):
    """Proxy request for game cover art."""
    # TODO: Implement art proxy with caching
    raise HTTPException(status_code=501, detail="Not implemented")