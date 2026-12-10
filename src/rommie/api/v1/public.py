"""Public API endpoints (no authentication required)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.models.romm_game import RomMGame
from rommie.schemas.public import (
    GameDetailResponse,
    PublicConfigResponse,
)

router = APIRouter(tags=["Public"])


@router.get("/config/public", response_model=PublicConfigResponse, summary="Public configuration")
async def get_public_config() -> PublicConfigResponse:
    """Get public configuration (enabled sources, features)."""
    settings = get_settings()

    enabled_sources = []
    if settings.sources.lolroms.enabled:
        enabled_sources.append(
            {
                "id": "lolroms",
                "name": "LOLROMs",
                "type": "http",
            }
        )
    if settings.sources.minerva.enabled:
        enabled_sources.append(
            {
                "id": "minerva",
                "name": "Minerva Archive",
                "type": "torrent",
            }
        )

    return PublicConfigResponse(
        app_name=settings.app.name,
        auth_mode=settings.auth.mode,
        enabled_sources=enabled_sources,
        search_providers=(
            ["playmatch", "hasheous"]
            if settings.search.playmatch_api_key or settings.search.hasheous_api_key
            else []
        ),
        max_concurrent_downloads=settings.downloads.max_concurrent,
    )


@router.get("/games/{game_id}", response_model=GameDetailResponse, summary="Get game details")
async def get_game(
    game_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> GameDetailResponse:
    """Get detailed game information including metadata provider links."""
    result = await session.execute(select(RomMGame).where(RomMGame.id == game_id))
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
) -> Response:
    """Proxy request for game cover art with caching."""
    import httpx

    from rommie.search.cache import SearchCacheManager

    result = await session.execute(select(RomMGame).where(RomMGame.id == game_id))
    game = result.scalar_one_or_none()

    if not game:
        raise HTTPException(status_code=404, detail="Game not found")

    # Find requested art
    art_url = None
    for media in game.media or []:
        if media.get("type") == type:
            art_url = media.get("url")
            break

    if not art_url:
        raise HTTPException(status_code=404, detail=f"No {type} art found for this game")

    # Check cache
    cache = SearchCacheManager()
    cache_key = f"art:{game_id}:{type}"
    cached = await cache.client.get(cache_key)

    if cached:
        # Return cached image
        import base64

        from fastapi.responses import Response

        image_data = base64.b64decode(cached)
        return Response(content=image_data, media_type="image/*")

    # Fetch from source
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(art_url)
            response.raise_for_status()

            # Cache the image (base64 encoded)
            import base64

            image_b64 = base64.b64encode(response.content).decode()
            await cache.client.setex(cache_key, 86400 * 7, image_b64)  # 7 days

            media_type = response.headers.get("content-type", "image/*")
            return Response(content=response.content, media_type=media_type)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch art: {str(e)}") from e
