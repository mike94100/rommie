"""Playmatch API client."""

from types import TracebackType
from typing import Any

import httpx
from pydantic import BaseModel

from rommie.config import get_settings


class PlaymatchGame(BaseModel):
    """Playmatch game result."""

    id: str
    name: str
    platform: str
    release_date: str | None = None
    developer: str | None = None
    publisher: str | None = None
    genre: list[str] = []
    players: int | None = None
    description: str | None = None
    cover_url: str | None = None
    screenshots: list[str] = []
    metadata_providers: dict[str, str] = {}  # provider -> external_id


class PlaymatchSearchResponse(BaseModel):
    """Playmatch search response."""

    results: list[PlaymatchGame]
    total: int
    page: int
    per_page: int


class PlaymatchClient:
    """Playmatch API client for game search by name."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.search.playmatch_api_url.rstrip("/")
        self.api_key = self.settings.search.playmatch_api_key
        self.client = httpx.AsyncClient(timeout=30.0)

    async def search(
        self,
        query: str,
        platform: str | None = None,
        limit: int = 20,
        page: int = 1,
    ) -> PlaymatchSearchResponse:
        """Search for games by name.

        Args:
            query: Game name to search for
            platform: Optional platform/console filter
            limit: Results per page
            page: Page number

        Returns:
            Search results
        """
        if not self.api_key:
            return PlaymatchSearchResponse(results=[], total=0, page=page, per_page=limit)

        params: dict[str, Any] = {
            "q": query,
            "limit": min(limit, 100),
            "page": page,
        }

        if platform:
            params["platform"] = platform

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

        try:
            response = await self.client.get(
                f"{self.base_url}/games/search",
                params=params,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()

            # Parse results
            results = [PlaymatchGame(**item) for item in data.get("results", [])]

            return PlaymatchSearchResponse(
                results=results,
                total=data.get("total", len(results)),
                page=data.get("page", page),
                per_page=data.get("per_page", limit),
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                raise Exception("Rate limited by Playmatch API") from e
            raise Exception(f"Playmatch API error: {e.response.status_code}") from e
        except Exception as e:
            raise Exception(f"Playmatch search failed: {str(e)}") from e

    async def get_game(self, game_id: str) -> PlaymatchGame | None:
        """Get detailed game information by ID."""
        if not self.api_key:
            return None

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

        try:
            response = await self.client.get(
                f"{self.base_url}/games/{game_id}",
                headers=headers,
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return PlaymatchGame(**response.json())
        except Exception:
            return None

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()

    async def __aenter__(self) -> "PlaymatchClient":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
