"""Source registry and base classes."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from rommie.models.download import DownloadSource as DownloadSourceModel
from rommie.schemas.sources import SourceTestResponse

# Concrete sources (lolroms/minerva) subclass the base classes defined in this
# module, so they are imported lazily in SourceRegistry._create_source to
# avoid a circular import at module load.


@dataclass
class SearchResult:
    """Result from source search."""

    source_id: str
    game_name: str
    game_console: str
    download_url: str
    hashes: dict[str, str]
    file_size: int | None = None
    metadata: dict[str, Any] | None = None


class BaseSource(ABC):
    """Base class for download sources."""

    def __init__(self, source_model: DownloadSourceModel) -> None:
        self.model = source_model
        self.config = source_model.config

    @property
    @abstractmethod
    def source_type(self) -> str:
        """Source type: 'http' or 'torrent'."""
        pass

    @property
    def source_id(self) -> str:
        return self.model.id

    @property
    def name(self) -> str:
        return self.model.name

    @property
    def priority(self) -> int:
        return self.model.priority

    @property
    def enabled(self) -> bool:
        return self.model.enabled

    @abstractmethod
    async def search(
        self,
        game_name: str,
        game_console: str,
        game_hashes: dict[str, str],
    ) -> list[SearchResult]:
        """Search for a game on this source."""
        pass

    @abstractmethod
    async def get_download_url(self, search_result: SearchResult) -> str:
        """Get direct download URL from search result."""
        pass

    async def test_connectivity(self) -> SourceTestResponse:
        """Test source connectivity."""
        return SourceTestResponse(
            success=True,
            message="Connectivity test not implemented",
            latency_ms=None,
        )

    async def health_check(self) -> str:
        """Perform health check, return status."""
        try:
            result = await self.test_connectivity()
            return "healthy" if result.success else "degraded"
        except Exception:
            return "down"


class HTTPSource(BaseSource):
    """Base class for HTTP download sources."""

    @property
    def source_type(self) -> str:
        return "http"

    async def get_download_url(self, search_result: SearchResult) -> str:
        return search_result.download_url


class TorrentSource(BaseSource):
    """Base class for torrent download sources."""

    @property
    def source_type(self) -> str:
        return "torrent"

    @abstractmethod
    async def get_magnet_or_torrent(self, search_result: SearchResult) -> str:
        """Get magnet link or torrent file URL."""
        pass

    @abstractmethod
    async def add_to_qbittorrent(self, magnet_or_url: str, game_name: str) -> str:
        """Add a magnet/torrent to qBittorrent, returning the torrent hash."""
        pass

    @abstractmethod
    async def wait_for_completion(
        self,
        torrent_hash: str,
        progress_callback: Callable[[Any], Awaitable[None]] | None = None,
    ) -> str:
        """Wait for the torrent to finish, returning the completed file path."""
        pass

    async def get_download_url(self, search_result: SearchResult) -> str:
        return await self.get_magnet_or_torrent(search_result)


class SourceRegistry:
    """Registry for managing download sources."""

    def __init__(self) -> None:
        self._sources: dict[str, BaseSource] = {}
        self._initialized = False

    async def initialize(self, session: AsyncSession) -> None:
        """(Re)load sources from database, replacing the in-memory map.

        Safe to call repeatedly (approval enqueue, source endpoints, health
        checks): always reflects current DB rows, so source create/update/
        delete via the API takes effect without a process restart.
        """
        from sqlalchemy import select

        result = await session.execute(select(DownloadSourceModel))
        source_models = result.scalars().all()

        loaded: dict[str, BaseSource] = {}
        for model in source_models:
            source = self._create_source(model)
            if source:
                loaded[model.id] = source

        self._sources = loaded
        self._initialized = True

    def _create_source(self, model: DownloadSourceModel) -> BaseSource | None:
        """Create source instance from model."""
        if model.id == "lolroms":
            from rommie.sources.http.lolroms import LOLROMsSource

            return LOLROMsSource(model)
        elif model.id == "minerva":
            from rommie.sources.torrent.minerva import MinervaSource

            return MinervaSource(model)
        # Add more sources here
        return None

    def get_source(self, source_id: str) -> BaseSource | None:
        """Get source by ID."""
        return self._sources.get(source_id)

    def get_enabled_sources(self, source_type: str | None = None) -> list[BaseSource]:
        """Get all enabled sources, optionally filtered by type."""
        sources = [s for s in self._sources.values() if s.enabled]
        if source_type:
            sources = [s for s in sources if s.source_type == source_type]
        return sorted(sources, key=lambda s: s.priority)

    def register_source(self, source: BaseSource) -> None:
        """Register a source instance."""
        self._sources[source.source_id] = source

    def unregister_source(self, source_id: str) -> None:
        """Unregister a source."""
        self._sources.pop(source_id, None)


# Global registry instance
_source_registry: SourceRegistry | None = None


def get_source_registry() -> SourceRegistry:
    """Get global source registry."""
    global _source_registry
    if _source_registry is None:
        _source_registry = SourceRegistry()
    return _source_registry


async def initialize_source_registry(session: AsyncSession) -> SourceRegistry:
    """Initialize and return source registry."""
    registry = get_source_registry()
    await registry.initialize(session)
    return registry
