"""Hasheous API client."""

from types import TracebackType

import httpx
from pydantic import BaseModel

from rommie.config import get_settings


class HasheousGame(BaseModel):
    """Hasheous game result."""

    name: str
    platform: str
    region: str | None = None
    developer: str | None = None
    publisher: str | None = None
    release_date: str | None = None
    genre: list[str] = []
    players: int | None = None
    description: str | None = None
    crc32: str | None = None
    md5: str | None = None
    sha1: str | None = None
    sha256: str | None = None
    file_size: int | None = None
    cover_url: str | None = None
    screenshots: list[str] = []
    metadata_providers: dict[str, str] = {}


class HasheousClient:
    """Hasheous API client for game lookup by hash."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.search.hasheous_api_url.rstrip("/")
        self.api_key = self.settings.search.hasheous_api_key
        self.client = httpx.AsyncClient(timeout=30.0)

    async def lookup(
        self,
        hash_value: str,
        algorithm: str = "sha256",
    ) -> HasheousGame | None:
        """Look up game by hash.

        Args:
            hash_value: Hash value to look up
            algorithm: Hash algorithm (crc32, md5, sha1, sha256)

        Returns:
            Game information or None if not found
        """
        if not self.api_key:
            return None

        # Validate algorithm
        valid_algorithms = ["crc32", "md5", "sha1", "sha256"]
        if algorithm not in valid_algorithms:
            raise ValueError(f"Invalid algorithm: {algorithm}. Must be one of {valid_algorithms}")

        # Validate hash format
        expected_lengths = {
            "crc32": 8,
            "md5": 32,
            "sha1": 40,
            "sha256": 64,
        }
        if len(hash_value) != expected_lengths[algorithm]:
            raise ValueError(f"Invalid {algorithm} hash length")

        params = {
            "hash": hash_value.lower(),
            "algorithm": algorithm,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }

        try:
            response = await self.client.get(
                f"{self.base_url}/lookup",
                params=params,
                headers=headers,
            )

            if response.status_code == 404:
                return None

            response.raise_for_status()
            data = response.json()

            return HasheousGame(**data)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                raise Exception("Rate limited by Hasheous API") from e
            raise Exception(f"Hasheous API error: {e.response.status_code}") from e
        except Exception as e:
            raise Exception(f"Hasheous lookup failed: {str(e)}") from e

    async def lookup_multiple(
        self,
        hashes: dict[str, str],
    ) -> HasheousGame | None:
        """Try multiple hashes in order of preference.

        Args:
            hashes: Dictionary of algorithm -> hash_value

        Returns:
            First matching game or None
        """
        # Order of preference
        preference = ["sha256", "sha1", "md5", "crc32"]

        for algo in preference:
            if algo in hashes and hashes[algo]:
                try:
                    result = await self.lookup(hashes[algo], algo)
                    if result:
                        return result
                except Exception:
                    continue

        return None

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()

    async def __aenter__(self) -> "HasheousClient":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()
