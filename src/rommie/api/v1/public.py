"""Game/public API endpoints.

Only ``/config/public`` is unauthenticated. Game detail and cover-art
endpoints require authentication (they expose library file paths/hashes
and proxy upstream fetches).
"""

import base64
import ipaddress
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_auth
from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.models.romm_game import RomMGame
from rommie.schemas.public import (
    GameDetailResponse,
    PublicConfigResponse,
)

router = APIRouter(tags=["Public"])

_ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/avif",
}
_MAX_ART_BYTES = 10 * 1024 * 1024


def _is_safe_art_url(url: str) -> bool:
    """Allow http(s) art URLs, blocking loopback/link-local literal hosts.

    Private-LAN hosts stay allowed (self-hosted RomM commonly serves media
    from a LAN address); combined with require_auth, an allowlisted image
    content-type, and a size cap, the residual DNS-based SSRF surface is
    limited to authenticated users.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in ("localhost",) or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True  # hostname — see docstring
    return not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def _allowed_image_content_type(value: str | None) -> str | None:
    content_type = (value or "").split(";")[0].strip().lower()
    return content_type if content_type in _ALLOWED_IMAGE_CONTENT_TYPES else None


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
    user_data: tuple = Depends(require_auth),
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
    user_data: tuple = Depends(require_auth),
) -> Response:
    """Proxy request for game cover art with caching (authenticated)."""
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

    if not _is_safe_art_url(art_url):
        raise HTTPException(status_code=502, detail="Art URL blocked")

    # Check cache (v2 format: "<content-type>\n<base64>")
    cache = SearchCacheManager()
    cache_key = f"art:v2:{game_id}:{type}"
    cached = await cache.client.get(cache_key)

    if cached:
        cached_type, _, cached_b64 = cached.partition("\n")
        media_type = _allowed_image_content_type(cached_type) or "image/png"
        return Response(
            content=base64.b64decode(cached_b64),
            media_type=media_type,
            headers={"X-Content-Type-Options": "nosniff"},
        )

    # Fetch from source: only allowlisted image types, size-capped streaming
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            async with client.stream("GET", art_url) as response:
                response.raise_for_status()

                content_type = _allowed_image_content_type(response.headers.get("content-type"))
                if content_type is None:
                    raise HTTPException(status_code=502, detail="Upstream art is not an image")

                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > _MAX_ART_BYTES:
                        raise HTTPException(status_code=502, detail="Upstream art too large")

            await cache.client.setex(
                cache_key, 86400 * 7, f"{content_type}\n{base64.b64encode(bytes(body)).decode()}"
            )
            return Response(
                content=bytes(body),
                media_type=content_type,
                headers={"X-Content-Type-Options": "nosniff"},
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch art: {e}") from e
