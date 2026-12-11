"""Search API endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_admin, require_auth
from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.schemas.search import SearchResponse
from rommie.search.cache import SearchCacheManager
from rommie.search.unified import (
    SearchResult,
    UnifiedSearch,
    search_result_from_dict,
    search_result_to_dict,
)

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("", response_model=SearchResponse, summary="Search games")
async def search_games(
    q: str = Query(..., min_length=1, description="Search query"),
    console: str | None = Query(None, description="Filter by console/platform"),
    limit: int = Query(20, ge=1, le=100, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    user_data: tuple = Depends(require_auth),
    session: AsyncSession = Depends(get_db_session),
) -> SearchResponse:
    """Search for games across RomM library and external APIs (Playmatch, Hasheous)."""
    get_settings()

    # Initialize cache manager
    cache = SearchCacheManager()

    # Initialize unified search
    unified_search = UnifiedSearch()

    fetch_limit = limit + offset
    try:
        # Try cache first (keyed by fetch size: pages slice one cached fetch)
        cached_results = await cache.get("unified", q, console, limit=fetch_limit)
        if cached_results:
            results = [search_result_from_dict(r) for r in cached_results]
        else:
            # Search across sources
            results = await unified_search.search_unified(
                name=q,
                console=console,
                limit=fetch_limit,
            )

            # Cache results — but never cache a total provider failure as an
            # empty result set (that would hide outages for the whole TTL).
            if results or not unified_search.last_errors:
                await cache.set(
                    "unified",
                    q,
                    [search_result_to_dict(r) for r in results],
                    console,
                    limit=fetch_limit,
                )

        # Apply pagination
        total = len(results)
        paginated = results[offset : offset + limit]

        return SearchResponse(
            query=q,
            console=console,
            total=total,
            limit=limit,
            offset=offset,
            results=[_convert_search_result(r) for r in paginated],
        )
    finally:
        await cache.close()
        await unified_search.close()


@router.get("/providers", summary="Get available search providers")
async def get_search_providers(
    user_data: tuple = Depends(require_auth),
) -> dict[str, Any]:
    """Get list of configured search providers."""
    settings = get_settings()

    providers = []
    if settings.search.playmatch_api_key:
        providers.append(
            {
                "id": "playmatch",
                "name": "Playmatch",
                "type": "name",
                "description": "Search by game name and console",
            }
        )
    if settings.search.hasheous_api_key:
        providers.append(
            {
                "id": "hasheous",
                "name": "Hasheous",
                "type": "hash",
                "description": "Search by file hash (CRC32, MD5, SHA-1, SHA-256)",
            }
        )

    return {"providers": providers}


@router.get("/cache/stats", summary="Get search cache statistics")
async def get_cache_stats(
    user_data: tuple = Depends(require_admin),
) -> dict[str, Any]:
    """Get search cache statistics (admin only)."""
    cache = SearchCacheManager()
    try:
        stats = await cache.get_stats()
        return stats
    finally:
        await cache.close()


@router.delete("/cache", summary="Clear search cache")
async def clear_search_cache(
    source: str | None = Query(None, description="Source to clear (playmatch, hasheous, unified)"),
    user_data: tuple = Depends(require_admin),
) -> dict[str, Any]:
    """Clear search cache (admin only)."""
    cache = SearchCacheManager()
    try:
        if source:
            count = await cache.clear_source(source)
        else:
            # Clear all sources
            count = 0
            for src in ["playmatch", "hasheous", "unified"]:
                count += await cache.clear_source(src)
        return {"cleared": count}
    finally:
        await cache.close()


def _convert_search_result(result: SearchResult) -> dict:
    """Convert SearchResult to dict for API response."""
    return {
        "source": result.source,
        "confidence": result.confidence.value,
        "matched_by": result.matched_by.value,
        "game": {
            "name": result.game.name,
            "console": result.game.console,
            "region": result.game.region,
            "developer": result.game.developer,
            "publisher": result.game.publisher,
            "release_date": result.game.release_date,
            "genre": result.game.genre,
            "players": result.game.players,
            "description": result.game.description,
            "hashes": result.game.hashes,
            "file_size": result.game.file_size,
            "cover_url": result.game.cover_url,
            "screenshots": result.game.screenshots,
            "metadata_providers": result.game.metadata_providers,
            "dat_name": result.game.dat_name,
            "dat_source": result.game.dat_source,
        },
        "metadata_providers": result.metadata_providers,
    }
