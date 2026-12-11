"""Unified search combining multiple sources."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

from rommie.search.hasheous import HasheousClient, HasheousGame
from rommie.search.playmatch import PlaymatchClient, PlaymatchGame
from rommie.utils.logging import get_logger

logger = get_logger(__name__)


class MatchConfidence(StrEnum):
    """Confidence level for search match."""

    EXACT = "exact"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class MatchMethod(StrEnum):
    """How the match was made."""

    HASH = "hash"
    NAME_CONSOLE = "name+console"
    NAME = "name"
    FUZZY = "fuzzy"


@dataclass
class SearchResult:
    """Unified search result."""

    source: str  # "playmatch", "hasheous", "romm"
    confidence: MatchConfidence
    game: "GameMetadata"
    matched_by: MatchMethod
    metadata_providers: dict[str, str]


@dataclass
class GameMetadata:
    """Unified game metadata."""

    name: str
    console: str
    region: str | None
    developer: str | None
    publisher: str | None
    release_date: str | None
    genre: list[str]
    players: int | None
    description: str | None
    hashes: dict[str, str]
    file_size: int | None
    cover_url: str | None
    screenshots: list[str]
    metadata_providers: dict[str, str]
    dat_name: str | None
    dat_source: str | None


def _coerce_enum[EnumT: StrEnum](cls: type[EnumT], value: Any, fallback: EnumT) -> EnumT:
    if isinstance(value, cls):
        return value
    try:
        return cls(str(value))
    except ValueError:
        return fallback


def search_result_to_dict(result: SearchResult) -> dict[str, Any]:
    """Serialize a SearchResult to a JSON-safe dict for the search cache."""
    data = asdict(result)
    data["confidence"] = result.confidence.value
    data["matched_by"] = result.matched_by.value
    return data


def search_result_from_dict(data: Mapping[str, Any]) -> SearchResult:
    """Rebuild a SearchResult from its cached dict form (post-JSON round-trip)."""
    game_defaults: dict[str, Any] = {
        "name": "",
        "console": "",
        "region": None,
        "developer": None,
        "publisher": None,
        "release_date": None,
        "genre": [],
        "players": None,
        "description": None,
        "hashes": {},
        "file_size": None,
        "cover_url": None,
        "screenshots": [],
        "metadata_providers": {},
        "dat_name": None,
        "dat_source": None,
    }
    game_data = {**game_defaults, **dict(data.get("game") or {})}
    return SearchResult(
        source=str(data.get("source", "")),
        confidence=_coerce_enum(MatchConfidence, data.get("confidence"), MatchConfidence.LOW),
        game=GameMetadata(**game_data),
        matched_by=_coerce_enum(MatchMethod, data.get("matched_by"), MatchMethod.NAME),
        metadata_providers=dict(data.get("metadata_providers") or {}),
    )


class UnifiedSearch:
    """Unified search across multiple sources with result merging."""

    def __init__(self) -> None:
        self.playmatch = PlaymatchClient()
        self.hasheous = HasheousClient()
        # Errors from the most recent search_unified call ("provider: error").
        # Callers use this to avoid caching total-failure empties as results.
        self.last_errors: list[str] = []

    async def search_by_name(
        self,
        name: str,
        console: str | None = None,
        limit: int = 20,
    ) -> list[SearchResult]:
        """Search by game name using Playmatch."""
        results = []

        # Search Playmatch
        try:
            pm_results = await self.playmatch.search(name, console, limit)
            for game in pm_results.results:
                results.append(self._convert_playmatch(game))
        except Exception as e:
            logger.warning("Playmatch search failed", error=str(e))
            self.last_errors.append(f"playmatch: {e}")

        return results

    async def search_by_hash(
        self,
        hashes: dict[str, str],
    ) -> list[SearchResult]:
        """Search by hash using Hasheous."""
        results = []

        try:
            game = await self.hasheous.lookup_multiple(hashes)
            if game:
                results.append(self._convert_hasheous(game))
        except Exception as e:
            logger.warning("Hasheous lookup failed", error=str(e))
            self.last_errors.append(f"hasheous: {e}")

        return results

    async def search_unified(
        self,
        name: str | None = None,
        console: str | None = None,
        hashes: dict[str, str] | None = None,
        limit: int = 20,
    ) -> list[SearchResult]:
        """Search across all sources and merge results."""
        self.last_errors = []
        all_results = []

        # Hash-based search (highest confidence)
        if hashes:
            hash_results = await self.search_by_hash(hashes)
            all_results.extend(hash_results)

        # Name-based search
        if name:
            name_results = await self.search_by_name(name, console, limit)
            all_results.extend(name_results)

        # Merge and deduplicate
        merged = self._merge_results(all_results)

        return merged[:limit]

    def _convert_playmatch(self, game: PlaymatchGame) -> SearchResult:
        """Convert Playmatch game to unified format."""
        return SearchResult(
            source="playmatch",
            confidence=MatchConfidence.HIGH,
            game=GameMetadata(
                name=game.name,
                console=game.platform,
                region=None,
                developer=game.developer,
                publisher=game.publisher,
                release_date=game.release_date,
                genre=game.genre,
                players=game.players,
                description=game.description,
                hashes={},
                file_size=None,
                cover_url=game.cover_url,
                screenshots=game.screenshots,
                metadata_providers=game.metadata_providers,
                dat_name=None,
                dat_source=None,
            ),
            matched_by=MatchMethod.NAME_CONSOLE,
            metadata_providers=game.metadata_providers,
        )

    def _convert_hasheous(self, game: HasheousGame) -> SearchResult:
        """Convert Hasheous game to unified format."""
        return SearchResult(
            source="hasheous",
            confidence=MatchConfidence.EXACT,
            game=GameMetadata(
                name=game.name,
                console=game.platform,
                region=game.region,
                developer=game.developer,
                publisher=game.publisher,
                release_date=game.release_date,
                genre=game.genre,
                players=game.players,
                description=game.description,
                hashes={
                    algo: value
                    for algo, value in {
                        "crc32": game.crc32,
                        "md5": game.md5,
                        "sha1": game.sha1,
                        "sha256": game.sha256,
                    }.items()
                    if value is not None
                },
                file_size=game.file_size,
                cover_url=game.cover_url,
                screenshots=game.screenshots,
                metadata_providers=game.metadata_providers,
                dat_name=None,
                dat_source=None,
            ),
            matched_by=MatchMethod.HASH,
            metadata_providers=game.metadata_providers,
        )

    def _merge_results(self, results: list[SearchResult]) -> list[SearchResult]:
        """Merge and deduplicate results from multiple sources."""
        # Group by game name + console (case-insensitive)
        groups: dict[tuple[str, str], list[SearchResult]] = {}

        for result in results:
            key = (result.game.name.lower(), result.game.console.lower())
            if key not in groups:
                groups[key] = []
            groups[key].append(result)

        merged = []
        for group_results in groups.values():
            # Sort by confidence (exact > high > medium > low)
            confidence_order = {
                MatchConfidence.EXACT: 0,
                MatchConfidence.HIGH: 1,
                MatchConfidence.MEDIUM: 2,
                MatchConfidence.LOW: 3,
            }
            group_results.sort(key=lambda r: confidence_order.get(r.confidence, 99))

            # Take the highest confidence result as base
            base = group_results[0]

            # Merge metadata providers from all sources
            all_providers = {}
            for r in group_results:
                all_providers.update(r.metadata_providers)

            # Merge hashes
            all_hashes = {}
            for r in group_results:
                for k, v in r.game.hashes.items():
                    if v and k not in all_hashes:
                        all_hashes[k] = v

            # Create merged result
            merged_game = GameMetadata(
                name=base.game.name,
                console=base.game.console,
                region=base.game.region,
                developer=base.game.developer,
                publisher=base.game.publisher,
                release_date=base.game.release_date,
                genre=base.game.genre,
                players=base.game.players,
                description=base.game.description,
                hashes=all_hashes,
                file_size=base.game.file_size,
                cover_url=base.game.cover_url,
                screenshots=base.game.screenshots,
                metadata_providers=all_providers,
                dat_name=base.game.dat_name,
                dat_source=base.game.dat_source,
            )

            merged.append(
                SearchResult(
                    source=base.source,
                    confidence=base.confidence,
                    game=merged_game,
                    matched_by=base.matched_by,
                    metadata_providers=all_providers,
                )
            )

        return merged

    async def close(self) -> None:
        """Close all clients."""
        await self.playmatch.close()
        await self.hasheous.close()

    async def __aenter__(self) -> "UnifiedSearch":
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: Any
    ) -> None:
        await self.close()
