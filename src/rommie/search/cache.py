"""Search cache manager using Valkey."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Any, cast

import valkey.asyncio as valkey
from sqlalchemy import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.config import get_settings
from rommie.models.search_cache import SearchCache


class SearchCacheManager:
    """Manages search result caching in Valkey with PostgreSQL backup."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = valkey.from_url(
            self.settings.valkey.url,
            decode_responses=True,
        )
        self.key_prefix = self.settings.valkey.key_prefix
        self.ttl_days = self.settings.search.cache_ttl_days

    def _make_key(self, source: str, query: str, console: str | None = None) -> str:
        """Create cache key."""
        parts = [source, query.lower()]
        if console:
            parts.append(console.lower())
        key_str = ":".join(parts)
        # Hash long keys
        if len(key_str) > 200:
            key_str = hashlib.sha256(key_str.encode()).hexdigest()[:32]
        return f"{self.key_prefix}search:{key_str}"

    async def get(
        self,
        source: str,
        query: str,
        console: str | None = None,
    ) -> list[dict] | None:
        """Get cached search results."""
        key = self._make_key(source, query, console)

        # Try Valkey first
        cached = await self.client.get(key)
        if cached:
            return cast("list[dict[str, Any]]", json.loads(cached))

        return None

    async def set(
        self,
        source: str,
        query: str,
        results: list[dict],
        console: str | None = None,
        ttl_days: int | None = None,
    ) -> None:
        """Cache search results."""
        key = self._make_key(source, query, console)
        ttl = timedelta(days=ttl_days or self.ttl_days)

        await self.client.setex(
            key,
            ttl,
            json.dumps(results),
        )

    async def delete(self, source: str, query: str, console: str | None = None) -> None:
        """Delete cached results."""
        key = self._make_key(source, query, console)
        await self.client.delete(key)

    async def clear_source(self, source: str) -> int:
        """Clear all cache entries for a source."""
        pattern = f"{self.key_prefix}search:{source}:*"
        keys = []
        async for key in self.client.scan_iter(match=pattern):
            keys.append(key)

        if keys:
            return int(await self.client.delete(*keys))
        return 0

    async def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        info = await self.client.info("memory")
        keys_count = 0
        async for _ in self.client.scan_iter(match=f"{self.key_prefix}search:*"):
            keys_count += 1

        return {
            "keys": keys_count,
            "memory_used": info.get("used_memory_human", "unknown"),
        }

    async def close(self) -> None:
        """Close Valkey connection."""
        await self.client.aclose()

    async def __aenter__(self) -> "SearchCacheManager":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()


# PostgreSQL-backed cache for persistence
class PersistentSearchCache:
    """Search cache with PostgreSQL persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.valkey_cache = SearchCacheManager()

    async def get(self, source: str, query: str, console: str | None = None) -> list[dict] | None:
        """Get from Valkey, fallback to PostgreSQL."""
        # Try Valkey first
        results = await self.valkey_cache.get(source, query, console)
        if results:
            return results

        # Fallback to PostgreSQL
        from sqlalchemy import select

        key = self.valkey_cache._make_key(source, query, console)
        result = await self.session.execute(select(SearchCache).where(SearchCache.key == key))
        cache_entry = result.scalar_one_or_none()

        if cache_entry and cache_entry.expires_at > datetime.now(UTC):
            # Restore to Valkey
            await self.valkey_cache.set(source, query, cache_entry.results, console)
            return cast("list[dict[str, Any]]", cache_entry.results)

        return None

    async def set(
        self,
        source: str,
        query: str,
        results: list[dict],
        console: str | None = None,
        ttl_days: int | None = None,
    ) -> None:
        """Set in both Valkey and PostgreSQL."""
        ttl = ttl_days or self.valkey_cache.ttl_days
        expires_at = datetime.now(UTC) + timedelta(days=ttl)
        key = self.valkey_cache._make_key(source, query, console)

        # Set in Valkey
        await self.valkey_cache.set(source, query, results, console, ttl_days)

        # Upsert in PostgreSQL
        from sqlalchemy.dialects.postgresql import insert

        stmt = (
            insert(SearchCache)
            .values(
                key=key,
                source=source,
                query=query,
                results=results,
                expires_at=expires_at,
            )
            .on_conflict_do_update(
                index_elements=["key"],
                set_={
                    "results": results,
                    "expires_at": expires_at,
                },
            )
        )
        await self.session.execute(stmt)
        await self.session.commit()

    async def cleanup_expired(self) -> int:
        """Clean up expired entries from PostgreSQL."""
        from sqlalchemy import delete

        result = cast(
            CursorResult[Any],
            await self.session.execute(
                delete(SearchCache).where(SearchCache.expires_at < datetime.now(UTC))
            ),
        )
        await self.session.commit()
        return int(result.rowcount or 0)
