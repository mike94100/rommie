"""RomM API client."""

import httpx
from typing import Any

from rommie.config import get_settings


class RomMClient:
    """RomM API client for library management."""
    
    def __init__(self):
        self.settings = get_settings()
        self.base_url = self.settings.romm.url.rstrip("/")
        self.api_key = self.settings.romm.api_key
        self._client: httpx.AsyncClient | None = None
    
    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=60.0,
                follow_redirects=True,
                headers={
                    "X-API-Key": self.api_key,
                    "Accept": "application/json",
                },
            )
        return self._client
    
    async def get_library(
        self,
        page: int = 1,
        limit: int = 100,
        search: str | None = None,
        console: str | None = None,
    ) -> dict:
        """Get RomM library games."""
        params = {"page": page, "limit": limit}
        if search:
            params["search"] = search
        if console:
            params["console"] = console
        
        response = await self.client.get(f"{self.base_url}/api/library", params=params)
        response.raise_for_status()
        return response.json()
    
    async def get_game(self, game_id: str) -> dict | None:
        """Get single game by ID."""
        response = await self.client.get(f"{self.base_url}/api/library/{game_id}")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    
    async def trigger_scan(self) -> dict:
        """Trigger RomM library scan."""
        response = await self.client.post(f"{self.base_url}/api/library/scan")
        response.raise_for_status()
        return response.json()
    
    async def get_scan_status(self) -> dict:
        """Get RomM scan status."""
        response = await self.client.get(f"{self.base_url}/api/library/scan/status")
        response.raise_for_status()
        return response.json()
    
    async def close(self):
        """Close HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()