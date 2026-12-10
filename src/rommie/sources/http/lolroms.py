"""LOLROMs.com HTTP download source."""

from types import TracebackType

import httpx

from rommie.models.download import DownloadSource as DownloadSourceModel
from rommie.schemas.sources import SourceTestResponse
from rommie.sources.registry import HTTPSource, SearchResult


class LOLROMsSource(HTTPSource):
    """LOLROMs.com download source."""

    def __init__(self, model: DownloadSourceModel) -> None:
        super().__init__(model)
        self.base_url = self.config.get("base_url", "https://lolroms.com")
        self.rate_limit = self.config.get("rate_limit", 0.5)
        self._client: httpx.AsyncClient | None = None
        self._last_request_time = 0.0

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; Rommie/0.1)",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                },
            )
        return self._client

    async def _rate_limit_wait(self) -> None:
        """Enforce rate limiting."""
        import asyncio
        import time

        min_interval = 1.0 / self.rate_limit if self.rate_limit > 0 else 0
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < min_interval:
            await asyncio.sleep(min_interval - elapsed)
        self._last_request_time = time.monotonic()

    async def search(
        self,
        game_name: str,
        game_console: str,
        game_hashes: dict[str, str],
    ) -> list[SearchResult]:
        """Search for a game on LOLROMs."""
        await self._rate_limit_wait()

        # Build search query
        query = f"{game_name} {game_console}"
        search_url = f"{self.base_url}/search"
        params = {"q": query}

        try:
            response = await self.client.get(search_url, params=params)
            response.raise_for_status()
            html = response.text

            # Parse results (simplified - actual parsing depends on site structure)
            results = self._parse_search_results(html, game_name, game_console)
            return results
        except Exception:
            # Log error and return empty
            return []

    def _parse_search_results(
        self,
        html: str,
        game_name: str,
        game_console: str,
    ) -> list[SearchResult]:
        """Parse search results from HTML."""
        results: list[SearchResult] = []

        # This is a placeholder - actual implementation would parse the HTML
        # For example, using BeautifulSoup or regex to extract:
        # - Game titles
        # - Download links
        # - File sizes
        # - Hashes (if available)

        # Example regex pattern (would need to be adapted to actual site):
        # pattern = r'<a href="(/roms/[^"]+)">([^<]+)</a>'

        return results

    async def get_download_url(self, search_result: SearchResult) -> str:
        """Get direct download URL."""
        # For LOLROMs, the search result should already contain the download URL
        # If not, we might need to follow a redirect page
        return search_result.download_url

    async def test_connectivity(self) -> SourceTestResponse:
        """Test if LOLROMs is accessible."""
        try:
            await self._rate_limit_wait()
            response = await self.client.get(self.base_url, timeout=10.0)
            return SourceTestResponse(
                success=response.status_code == 200,
                message=f"Status: {response.status_code}",
                latency_ms=int(response.elapsed.total_seconds() * 1000),
            )
        except Exception as e:
            return SourceTestResponse(success=False, message=str(e), latency_ms=None)

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "LOLROMsSource":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
