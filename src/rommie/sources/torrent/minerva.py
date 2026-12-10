"""Minerva-archive.com torrent source."""

from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import Any

import httpx

from rommie.models.download import DownloadSource as DownloadSourceModel
from rommie.schemas.sources import SourceTestResponse
from rommie.sources.registry import SearchResult, TorrentSource
from rommie.sources.torrent.qbittorrent import QBittorrentClient, TorrentInfo, TorrentState


class MinervaSource(TorrentSource):
    """Minerva-archive.com torrent source using qBittorrent."""

    def __init__(self, model: DownloadSourceModel) -> None:
        super().__init__(model)
        self.base_url = self.config.get("base_url", "https://minerva-archive.com")
        self.qbittorrent = QBittorrentClient(
            base_url=self.config.get("qbittorrent_url", "http://qbittorrent:8080"),
            username=self.config.get("qbittorrent_user", "admin"),
            password=self.config.get("qbittorrent_pass", "admin"),
        )
        self.category = self.config.get("qbittorrent_category", "rommie")
        self.save_path = self.config.get("qbittorrent_save_path", "/downloads/torrents")
        self._client: httpx.AsyncClient | None = None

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

    async def search(
        self,
        game_name: str,
        game_console: str,
        game_hashes: dict[str, str],
    ) -> list[SearchResult]:
        """Search for a game on Minerva."""
        # Build search query
        query = f"{game_name} {game_console}"
        search_url = f"{self.base_url}/search"
        params = {"q": query}

        try:
            response = await self.client.get(search_url, params=params)
            response.raise_for_status()
            html = response.text

            # Parse results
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
        """Parse search results from Minerva HTML."""
        results: list[SearchResult] = []

        # This is a placeholder - actual implementation would parse Minerva's HTML
        # Minerva typically has a table or list of torrents with:
        # - Game name
        # - Magnet links or .torrent download links
        # - File sizes
        # - Seed/peer counts

        # Example patterns to look for:
        # - Magnet links: magnet:?xt=urn:btih:...
        # - Torrent links: /download/[hash].torrent

        return results

    async def get_magnet_or_torrent(self, search_result: SearchResult) -> str:
        """Get magnet link or torrent URL."""
        return search_result.download_url

    async def add_to_qbittorrent(
        self,
        magnet_or_url: str,
        game_name: str,
    ) -> str:
        """Add torrent to qBittorrent and return hash."""
        # Add torrent to qBittorrent
        await self.qbittorrent.add_torrent(
            magnet_or_url,
            category=self.category,
            save_path=self.save_path,
            tags=["rommie", game_name],
        )

        # Wait a moment and find the torrent by name
        import asyncio

        await asyncio.sleep(2)

        torrents = await self.qbittorrent.get_torrents(category=self.category)
        for torrent in torrents:
            if game_name.lower() in torrent.name.lower():
                return torrent.hash

        # If not found, return the first torrent in category
        if torrents:
            return torrents[0].hash

        raise Exception("Torrent not found in qBittorrent after adding")

    async def wait_for_completion(
        self,
        torrent_hash: str,
        progress_callback: Callable[[TorrentInfo], Awaitable[None]] | None = None,
    ) -> str:
        """Wait for torrent to complete downloading.

        Returns:
            Path to completed files
        """
        import asyncio

        while True:
            torrent = await self.qbittorrent.get_torrent(torrent_hash)
            if not torrent:
                raise Exception("Torrent disappeared from qBittorrent")

            if progress_callback:
                await progress_callback(torrent)

            if torrent.state == TorrentState.COMPLETED:
                return torrent.save_path

            if torrent.state == TorrentState.ERROR:
                raise Exception(f"Torrent error: {torrent.state}")

            await asyncio.sleep(10)  # Check every 10 seconds

    def _get_completed_file_path(self, torrent: TorrentInfo) -> str:
        """Get the path to completed torrent files."""
        # qBittorrent saves files in save_path/torrent_name/
        # or save_path/ for single file torrents
        import os

        save_path = torrent.save_path
        torrent_name = torrent.name

        # Check if it's a directory
        full_path = os.path.join(save_path, torrent_name)
        if os.path.isdir(full_path):
            # Find the actual ROM file inside
            for root, _dirs, files in os.walk(full_path):
                for file in files:
                    if file.lower().endswith(
                        (
                            ".zip",
                            ".7z",
                            ".rar",
                            ".iso",
                            ".bin",
                            ".cue",
                            ".nes",
                            ".sfc",
                            ".n64",
                            ".gba",
                            ".gbc",
                            ".gb",
                            ".z64",
                            ".v64",
                            ".md",
                            ".smd",
                            ".gen",
                            ".iso",
                            ".chd",
                            ".cue",
                            ".img",
                        )
                    ):
                        return os.path.join(root, file)
        else:
            # Single file
            if os.path.isfile(full_path):
                return full_path

        # Fallback: return the torrent path
        return full_path

    async def test_connectivity(self) -> SourceTestResponse:
        """Test Minerva and qBittorrent connectivity."""
        results: dict[str, dict[str, Any]] = {}

        # Test Minerva
        try:
            response = await self.client.get(self.base_url, timeout=10.0)
            results["minerva"] = {
                "success": response.status_code == 200,
                "message": f"Status: {response.status_code}",
            }
        except Exception as e:
            results["minerva"] = {"success": False, "message": str(e)}

        # Test qBittorrent
        try:
            version = await self.qbittorrent.get_app_version()
            results["qbittorrent"] = {
                "success": True,
                "message": f"qBittorrent v{version}",
            }
        except Exception as e:
            results["qbittorrent"] = {"success": False, "message": str(e)}

        overall_success = all(r.get("success", False) for r in results.values())

        return SourceTestResponse(
            success=overall_success,
            message=(
                f"Minerva: {results['minerva']['message']}, "
                f"qBittorrent: {results['qbittorrent']['message']}"
            ),
            latency_ms=None,
        )

    async def close(self) -> None:
        """Close clients."""
        if self._client:
            await self._client.aclose()
            self._client = None
        await self.qbittorrent.close()

    async def __aenter__(self) -> "MinervaSource":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
