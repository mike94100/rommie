"""LOLROMs.com HTTP download source.

LOLROMs is a server-rendered directory tree (no API). Search is a plain
``GET /?q=<name>`` returning rows of direct file links::

    <div class="row"><a href="/Nintendo/DS/…/Game (USA).7z">Game (USA).7z</a>
    <span class="file-meta">2026-12-08 • 10.5 MB</span></div>

Files are almost always ``.7z`` archives; the download task extracts and
verifies the inner ROM (see rommie.downloads.archive).
"""

import re
from html.parser import HTMLParser
from types import TracebackType
from urllib.parse import unquote, urljoin, urlparse

import httpx

from rommie.models.download import DownloadSource as DownloadSourceModel
from rommie.schemas.sources import SourceTestResponse
from rommie.sources.registry import HTTPSource, SearchResult
from rommie.utils.logging import get_logger

logger = get_logger(__name__)

# RomM console slug/name -> LOLROMs path-segment aliases (lowercase).
_CONSOLE_PATH_ALIASES: dict[str, tuple[str, ...]] = {
    "nes": ("nintendo entertainment system",),
    "famicom": ("nintendo entertainment system", "super famicom"),
    "snes": ("super nintendo", "super famicom"),
    "n64": ("nintendo 64",),
    "nintendo 64": ("nintendo 64",),
    "gamecube": ("gamecube",),
    "gc": ("gamecube",),
    "wii": ("wii",),
    "wiiu": ("wii u",),
    "wii u": ("wii u",),
    "switch": ("switch",),
    "ds": ("nintendo ds", "ds"),
    "nintendo ds": ("nintendo ds", "ds"),
    "3ds": ("3ds",),
    "gb": ("game boy",),
    "gameboy": ("game boy",),
    "game boy": ("game boy",),
    "gbc": ("game boy color",),
    "game boy color": ("game boy color",),
    "gba": ("game boy advance",),
    "game boy advance": ("game boy advance",),
    "genesis": ("mega drive - genesis", "mega drive-genesis", "genesis"),
    "mega drive": ("mega drive - genesis", "mega drive-genesis"),
    "sega genesis": ("mega drive - genesis", "mega drive-genesis"),
    "mastersystem": ("master system - mark iii", "master system"),
    "master system": ("master system - mark iii", "master system"),
    "segacd": ("sega cd",),
    "sega cd": ("sega cd",),
    "saturn": ("saturn",),
    "dreamcast": ("dreamcast",),
    "psx": ("playstation",),
    "ps1": ("playstation",),
    "playstation": ("playstation",),
    "ps2": ("playstation 2",),
    "playstation 2": ("playstation 2",),
    "psp": ("playstation portable",),
    "playstation portable": ("playstation portable",),
    "ps3": ("playstation 3",),
    "ps4": ("playstation 4",),
    "ps5": ("playstation 5",),
    "psvita": ("playstation vita",),
    "playstation vita": ("playstation vita",),
    "atari2600": ("atari 2600", "atari"),
    "atari 2600": ("atari 2600", "atari"),
    "turbografx16": ("turbografx-16", "pc-engine", "pc engine"),
    "pc engine": ("turbografx-16", "pc-engine", "pc engine"),
    "neogeo": ("neogeo", "neo geo"),
    "neo geo": ("neogeo", "neo geo"),
    "virtualboy": ("virtual boy",),
    "virtual boy": ("virtual boy",),
    "xbox": ("xbox",),
}

_BAD_TAGS = ("(demo)", "(proto", "(beta", "(sample)", "(pirate)", "(aftermarket")


class _RowParser(HTMLParser):
    """Collect (text, href, file-meta) triples from LOLROMs result rows."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, str, str]] = []
        self._in_row = False
        self._depth = 0
        self._href: str | None = None
        self._link_text: list[str] = []
        self._meta_text: list[str] = []
        self._capture: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "div" and not self._in_row and "row" in (attr.get("class") or "").split():
            self._in_row = True
            self._depth = 1
            self._href = None
            self._link_text = []
            self._meta_text = []
            return
        if self._in_row:
            if tag == "div":
                self._depth += 1
            elif tag == "a" and self._href is None:
                self._href = attr.get("href")
                self._capture = "link"
            elif tag == "span" and "file-meta" in (attr.get("class") or "").split():
                self._capture = "meta"

    def handle_endtag(self, tag: str) -> None:
        if not self._in_row:
            return
        if (tag, self._capture) in (("a", "link"), ("span", "meta")):
            self._capture = None
        elif tag == "div":
            self._depth -= 1
            if self._depth <= 0:
                if self._href:
                    self.rows.append(
                        (
                            "".join(self._link_text).strip(),
                            self._href,
                            "".join(self._meta_text).strip(),
                        )
                    )
                self._in_row = False

    def handle_data(self, data: str) -> None:
        if self._capture == "link":
            self._link_text.append(data)
        elif self._capture == "meta":
            self._meta_text.append(data)


def _parse_size(meta: str) -> int | None:
    match = re.search(r"([\d.]+)\s*(B|KB|MB|GB)\b", meta)
    if not match:
        return None
    value, unit = float(match.group(1)), match.group(2)
    multipliers = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}
    return int(value * multipliers[unit])


def _path_segments(url: str) -> list[str]:
    return [unquote(part).lower() for part in urlparse(url).path.split("/") if part]


def _console_matches(url: str, console: str, *, exact: bool) -> bool:
    key = console.lower().strip().replace("_", " ").replace("-", " ")
    aliases = _CONSOLE_PATH_ALIASES.get(key, (key,))
    segments = _path_segments(url)
    if exact:
        return any(segment in aliases for segment in segments)
    return any(alias in segment for segment in segments for alias in aliases)


def _result_sort_key(result: SearchResult, game_name: str) -> tuple[int, int, int]:
    name = result.game_name.lower()
    target = game_name.lower()
    # Exact DAT stem ("Game (USA)") beats prefixed combos ("Game + …") and
    # loose substring hits.
    if name == target or name.startswith(f"{target} ("):
        exact_start = 0
    elif name.startswith(target):
        exact_start = 1
    else:
        exact_start = 2
    bad_tag = 1 if any(tag in name for tag in _BAD_TAGS) else 0
    if "(usa" in name:
        region_rank = 0
    elif "(world" in name:
        region_rank = 1
    elif "(europe" in name:
        region_rank = 2
    elif "(japan" in name:
        region_rank = 3
    else:
        region_rank = 4
    return (exact_start, bad_tag, region_rank)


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
        """Search for a game on LOLROMs via the site-wide ``/?q=`` search."""
        await self._rate_limit_wait()

        search_url = f"{self.base_url.rstrip('/')}/"
        try:
            response = await self.client.get(search_url, params={"q": game_name})
            response.raise_for_status()
            return self._parse_search_results(
                response.text, game_name, game_console, base_url=self.base_url
            )
        except Exception as e:
            logger.warning("LOLROMs search failed", game_name=game_name, error=str(e))
            return []

    @staticmethod
    def _parse_search_results(
        html: str,
        game_name: str,
        game_console: str,
        base_url: str = "https://lolroms.com",
    ) -> list[SearchResult]:
        """Parse LOLROMs search-result rows into SearchResults.

        Console filtering is local (results span all systems): exact
        path-segment alias matches win, then substring matches. Results are
        ranked exact-name → non-demo/proto/beta → USA/World/Europe/Japan.
        """
        parser = _RowParser()
        parser.feed(html)

        results: list[SearchResult] = []
        for filename, href, meta in parser.rows:
            segments = _path_segments(href)
            system = segments[1] if len(segments) > 1 else ""
            stem = filename.rsplit(".", 1)[0] if "." in filename else filename
            results.append(
                SearchResult(
                    source_id="lolroms",
                    game_name=stem,
                    game_console=system,
                    download_url=urljoin(f"{base_url.rstrip('/')}/", href),
                    hashes={},
                    file_size=_parse_size(meta),
                    metadata={"path": href, "meta": meta},
                )
            )

        if game_console:
            exact = [
                r for r in results if _console_matches(r.download_url, game_console, exact=True)
            ]
            if exact:
                results = exact
            else:
                results = [
                    r
                    for r in results
                    if _console_matches(r.download_url, game_console, exact=False)
                ]

        results.sort(key=lambda r: _result_sort_key(r, game_name))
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
