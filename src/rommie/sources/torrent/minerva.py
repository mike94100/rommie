"""Minerva-archive.com torrent source."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import TracebackType
from typing import Any

import httpx

from rommie.models.download import DownloadSource as DownloadSourceModel
from rommie.schemas.sources import SourceTestResponse
from rommie.sources.http.lolroms import _CONSOLE_PATH_ALIASES, _result_sort_key
from rommie.sources.registry import SearchResult, TorrentSource
from rommie.sources.torrent.qbittorrent import (
    QBittorrentClient,
    TorrentFile,
    TorrentInfo,
    TorrentState,
)
from rommie.utils.crypto import normalized_hashes
from rommie.utils.logging import get_logger
from rommie.utils.paths import validate_path

logger = get_logger(__name__)

_ROM_DATA_RE = re.compile(
    r"<script\b[^>]*\bid\s*=\s*([\"'])rom-data\1[^>]*>(.*?)</script>",
    flags=re.IGNORECASE | re.DOTALL,
)

_ROM_EXTENSIONS = (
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
    ".chd",
    ".img",
)


class MinervaSource(TorrentSource):
    """Minerva-archive.com torrent source using qBittorrent."""

    def __init__(self, model: DownloadSourceModel) -> None:
        super().__init__(model)
        self.base_url = self.config.get("base_url", "https://minerva-archive.org")
        self.qbittorrent = QBittorrentClient(
            base_url=self.config.get("qbittorrent_url", "http://qbittorrent:8080"),
            username=self.config.get("qbittorrent_user", "admin"),
            password=self.config.get("qbittorrent_pass", "admin"),
        )
        self.category = self.config.get("qbittorrent_category", "rommie")
        self.save_path = self.config.get("qbittorrent_save_path", "/downloads/torrents")
        self._client: httpx.AsyncClient | None = None
        self._consoles_cache: list[str] | None = None
        self._rom_details_cache: dict[str, dict[str, Any]] = {}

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
        """Search Minerva via its JSON API (used by the site's own search UI).

        ``GET /v1/api/rom/search?query=<lowercased>&offset=0`` returns
        ``[{id, full_path, magnet, so_id}]`` (~100/page, not relevance
        ordered). Magnets are per-collection (group/system sets), so file
        selection happens at add-time via qBittorrent file priorities.
        429/503 means the archive is busy — back off and retry briefly.

        Console handling: resolve the Minerva console name from the
        ``/v1/api/rom/filters`` list and filter server-side; if unresolved,
        paginate up to 5 pages until a client-side console match appears.
        """
        console_name = await self._resolve_console_name(game_console) if game_console else None

        collected: list[dict[str, Any]] = []
        offset = 0
        for _page in range(5):
            items = await self._fetch_search_page(
                game_name.lower(), offset=offset, console_name=console_name
            )
            if not items:
                break
            collected.extend(items)
            if console_name:
                break
            if game_console and self._any_console_match(collected, game_console):
                break
            if len(items) < 100:
                break
            offset += len(items)

        return self._parse_search_results(
            collected, game_name, "" if console_name else game_console
        )

    async def _fetch_search_page(
        self, query: str, *, offset: int, console_name: str | None
    ) -> list[dict[str, Any]] | None:
        search_url = f"{self.base_url.rstrip('/')}/v1/api/rom/search"
        params: dict[str, str | int] = {"query": query, "offset": offset}
        if console_name:
            params["console"] = console_name

        for attempt in range(4):
            try:
                response = await self.client.get(search_url, params=params)
                if response.status_code in (429, 503) and attempt < 3:
                    await asyncio.sleep(2**attempt)
                    continue
                response.raise_for_status()
                items = response.json()
                if not isinstance(items, list):
                    logger.warning("Minerva search returned non-list payload", query=query)
                    return []
                return items
            except Exception as e:
                logger.warning("Minerva search failed", query=query, error=str(e))
                return None
        return None

    @staticmethod
    def _aliases_for(game_console: str) -> tuple[str, ...]:
        key = game_console.lower().strip().replace("_", " ").replace("-", " ")
        return _CONSOLE_PATH_ALIASES.get(key, (key,))

    def _any_console_match(self, items: list[dict[str, Any]], game_console: str) -> bool:
        aliases = self._aliases_for(game_console)
        return any(
            alias in str(item.get("full_path") or "").lower() for item in items for alias in aliases
        )

    async def _resolve_console_name(self, game_console: str) -> str | None:
        """Map a RomM console name to Minerva's console list (cached)."""
        if self._consoles_cache is None:
            try:
                response = await self.client.get(f"{self.base_url.rstrip('/')}/v1/api/rom/filters")
                response.raise_for_status()
                data = response.json()
                consoles = data.get("consoles") if isinstance(data, dict) else None
                if isinstance(consoles, list):
                    self._consoles_cache = [str(c) for c in consoles]
            except Exception as e:
                logger.warning("Minerva filters fetch failed", error=str(e))
                return None

        if not self._consoles_cache:
            return None

        lowered = {name.lower(): name for name in self._consoles_cache}
        aliases = self._aliases_for(game_console)
        for alias in aliases:
            if alias in lowered:
                return lowered[alias]
        for alias in aliases:
            for lowered_name, original in lowered.items():
                if alias in lowered_name:
                    return original
        return None

    def _parse_search_results(
        self,
        items: list[dict[str, Any]],
        game_name: str,
        game_console: str,
    ) -> list[SearchResult]:
        """Map Minerva API items to SearchResults (magnet = download_url)."""
        results: list[SearchResult] = []
        for item in items:
            full_path = str(item.get("full_path") or "")
            magnet = str(item.get("magnet") or "")
            if not full_path or not magnet:
                continue

            filename = Path(full_path).name
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            segments = [p for p in full_path.replace("\\", "/").split("/") if p and p != "."]
            system = segments[1] if len(segments) > 2 else (segments[0] if segments else "")
            infohash_match = re.search(r"xt=urn:btih:([a-zA-Z0-9]+)", magnet)

            results.append(
                SearchResult(
                    source_id="minerva",
                    game_name=stem,
                    game_console=system,
                    download_url=magnet,
                    hashes={},
                    file_size=None,
                    metadata={
                        "path": full_path,
                        "so_id": item.get("so_id"),
                        "rom_id": item.get("id"),
                        "infohash": infohash_match.group(1).lower() if infohash_match else None,
                    },
                )
            )

        if game_console:
            aliases = self._aliases_for(game_console)
            results = [
                r
                for r in results
                if any(
                    alias in str((r.metadata or {}).get("path", "")).lower() for alias in aliases
                )
            ]

        results.sort(key=lambda r: _result_sort_key(r, game_name))
        return results

    async def get_rom_details(self, rom_id: Any) -> dict[str, Any] | None:
        """Fetch the Minerva detail page and parse its ``rom-data`` JSON.

        The search API items carry only {id, full_path, magnet, so_id}; the
        detail page embeds hashes/size for the ROM itself (inner file) in
        ``<script id="rom-data" type="application/json">``. Successes are
        cached per instance (keyed by ``str(rom_id)``); failures are not
        cached. One 429/503 retry after 1s, mirroring search. Returns None
        on any failure.
        """
        cache: dict[str, dict[str, Any]] = getattr(self, "_rom_details_cache", None) or {}
        self._rom_details_cache = cache
        cache_key = str(rom_id)
        if cache_key in cache:
            return cache[cache_key]

        url = f"{self.base_url.rstrip('/')}/rom"
        for attempt in range(2):
            try:
                response = await self.client.get(url, params={"id": rom_id}, timeout=10.0)
                if response.status_code in (429, 503) and attempt == 0:
                    await asyncio.sleep(1)
                    continue
                response.raise_for_status()
                match = _ROM_DATA_RE.search(response.text)
                if not match:
                    logger.warning("Minerva rom-data script not found", rom_id=str(rom_id))
                    return None
                try:
                    parsed = json.loads(match.group(2).strip())
                except ValueError as e:
                    logger.warning(
                        "Minerva rom-data JSON malformed", rom_id=str(rom_id), error=str(e)
                    )
                    return None
                if not isinstance(parsed, dict):
                    logger.warning("Minerva rom-data is not an object", rom_id=str(rom_id))
                    return None
                cache[cache_key] = parsed
                return parsed
            except Exception as e:
                logger.warning("Minerva rom details fetch failed", rom_id=str(rom_id), error=str(e))
                return None
        return None

    async def enrich_candidate_hashes(
        self, results: list[SearchResult], *, limit: int = 10
    ) -> list[SearchResult]:
        """Fill hashes/file_size/metadata from detail pages (bounded).

        Only the first ``limit`` results (in given order) that have a
        metadata ``rom_id`` and empty hashes are fetched. Failures leave
        hashes={}. Mutates results in place and returns the same list.
        search() itself never calls this (keeps UI search fast).
        """
        remaining = limit
        for result in results:
            if remaining <= 0:
                break
            if result.hashes:
                continue
            metadata = result.metadata or {}
            rom_id = metadata.get("rom_id")
            if rom_id is None:
                continue
            remaining -= 1
            details = await self.get_rom_details(rom_id)
            if not details:
                continue
            detail_hashes = {
                algo: str(details[algo])
                for algo in ("crc32", "md5", "sha1", "sha256")
                if details.get(algo)
            }
            result.hashes = normalized_hashes(detail_hashes)
            size = details.get("size")
            if isinstance(size, int) and not isinstance(size, bool):
                result.file_size = size
            if result.metadata is None:
                result.metadata = {}
            # Merge scalar detail region/file_name/console; never touch
            # path/so_id/infohash/rom_id already on the result.
            for key in ("region", "file_name", "console"):
                value = details.get(key)
                if isinstance(value, (str, int, float, bool)):
                    result.metadata[key] = value
        return results

    @staticmethod
    def _select_torrent_file(files: list[TorrentFile], game_name: str) -> TorrentFile | None:
        """Pick the ROM file to download from a (collection) torrent."""
        rom_files = [f for f in files if Path(f.name).suffix.lower() in _ROM_EXTENSIONS]
        if not rom_files:
            return None

        stem = game_name.lower()
        tiers = (
            [f for f in rom_files if Path(f.name).stem.lower() == stem],
            [f for f in rom_files if Path(f.name).stem.lower().startswith(stem)],
            [f for f in rom_files if stem in f.name.lower()],
        )
        for tier in tiers:
            if tier:
                return max(tier, key=lambda f: f.size)
        return None

    async def get_magnet_or_torrent(self, search_result: SearchResult) -> str:
        """Get magnet link or torrent URL."""
        return search_result.download_url

    async def add_to_qbittorrent(
        self,
        magnet_or_url: str,
        game_name: str,
    ) -> str:
        """Add torrent, select only the wanted ROM file, return its hash.

        Minerva magnets are per-collection torrents (whole system sets), so
        after locating the torrent we set every other file's priority to 0
        and only the selected ROM file to 1 — otherwise qBittorrent would
        download the entire collection.
        """
        await self.qbittorrent.add_torrent(
            magnet_or_url,
            category=self.category,
            save_path=self.save_path,
            tags=["rommie", game_name],
        )

        torrent_hash: str | None = None
        for _ in range(10):
            await asyncio.sleep(2)
            torrents = await self.qbittorrent.get_torrents(category=self.category)
            # Exact-name match first, then containment. Never fall back to an
            # unrelated torrent in the category — a wrong hash downloads the
            # wrong game under concurrency.
            match = next(
                (t for t in torrents if t.name.lower() == game_name.lower()),
                next(
                    (t for t in torrents if game_name.lower() in t.name.lower()),
                    None,
                ),
            )
            if match is not None:
                torrent_hash = match.hash
                break

        if torrent_hash is None:
            raise Exception("Torrent not found in qBittorrent after adding")

        files: list[TorrentFile] = []
        for _ in range(15):
            files = await self.qbittorrent.get_torrent_files(torrent_hash)
            if files:
                break
            await asyncio.sleep(2)

        target = self._select_torrent_file(files, game_name)
        if target is None:
            raise Exception("No matching ROM file in torrent after adding")

        others = [f.index for f in files if f.index != target.index]
        if others:
            await self.qbittorrent.set_file_priority(torrent_hash, others, 0)
        await self.qbittorrent.set_file_priority(torrent_hash, [target.index], 1)

        return torrent_hash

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

            # No "completed" wire state exists: finished = progress 1.0
            # (state will be an UP-family/checkingUP value).
            if torrent.is_complete:
                return torrent.save_path

            if torrent.state in (TorrentState.ERROR, TorrentState.MISSING_FILES):
                raise Exception(f"Torrent error: {torrent.state}")

            await asyncio.sleep(10)  # Check every 10 seconds

    def _get_completed_file_path(self, torrent: TorrentInfo) -> str:
        """Get the path to the completed ROM file for a torrent.

        Multi-file torrents save under ``save_path/torrent_name/``: pick the
        largest recognised ROM file inside. The result is validated to stay
        within the torrent save path before any verification/placement.
        """
        save_base = Path(torrent.save_path)
        full_path = save_base / torrent.name

        candidate: Path | None = None
        if full_path.is_dir():
            matches = [
                path
                for path in full_path.rglob("*")
                if path.is_file() and path.suffix.lower() in _ROM_EXTENSIONS
            ]
            if matches:
                candidate = max(matches, key=lambda p: p.stat().st_size)
        elif full_path.is_file():
            candidate = full_path

        if candidate is None:
            candidate = full_path

        return str(validate_path(candidate, allowed_bases=[save_base]))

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
