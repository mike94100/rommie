"""Search cache manager using Valkey.

Valkey is the only search cache (TTL keys, AOF-persisted). Postgres is the
system of record for domain data and deliberately does not cache search
results — the former PostgreSQL fallback layer was removed as dead code.
"""

import hashlib
import json
from datetime import timedelta
from types import TracebackType
from typing import Any, cast

import valkey.asyncio as valkey

from rommie.config import get_settings


class SearchCacheManager:
    """Manages search result caching in Valkey."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = valkey.from_url(
            self.settings.valkey.url,
            decode_responses=True,
        )
        self.key_prefix = self.settings.valkey.key_prefix
        self.ttl_days = self.settings.search.cache_ttl_days

    def _make_key(
        self, source: str, query: str, console: str | None = None, limit: int | None = None
    ) -> str:
        """Create cache key (limit-scoped: fetches are sized limit+offset)."""
        parts = [source, query.lower()]
        if console:
            parts.append(console.lower())
        if limit is not None:
            parts.append(f"limit={limit}")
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
        limit: int | None = None,
    ) -> list[dict] | None:
        """Get cached search results."""
        key = self._make_key(source, query, console, limit=limit)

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
        limit: int | None = None,
    ) -> None:
        """Cache search results."""
        key = self._make_key(source, query, console, limit=limit)
        ttl = timedelta(days=ttl_days or self.ttl_days)

        await self.client.setex(
            key,
            ttl,
            json.dumps(results),
        )

    async def delete(
        self,
        source: str,
        query: str,
        console: str | None = None,
        limit: int | None = None,
    ) -> None:
        """Delete cached results."""
        key = self._make_key(source, query, console, limit=limit)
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
