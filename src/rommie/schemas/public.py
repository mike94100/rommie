"""Public API schemas."""

from typing import Any
from pydantic import BaseModel, Field, ConfigDict


class PublicConfigResponse(BaseModel):
    """Public configuration response."""
    model_config = ConfigDict(from_attributes=True)
    
    app_name: str
    auth_mode: str
    enabled_sources: list[dict[str, str]]
    search_providers: list[str]
    max_concurrent_downloads: int


class SearchResponse(BaseModel):
    """Search results response."""
    model_config = ConfigDict(from_attributes=True)
    
    query: str
    console: str | None
    total: int
    limit: int
    offset: int
    results: list[dict[str, Any]]


class GameDetailResponse(BaseModel):
    """Detailed game information."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    console: str
    region: str | None
    developer: str | None
    publisher: str | None
    release_date: str | None
    genre: list[str]
    players: int | None
    description: str | None
    hashes: dict[str, str | None]
    file_size: int
    file_path: str
    media: list[dict[str, Any]]
    metadata_providers: dict[str, str]
    dat_name: str | None
    dat_source: str | None
    last_synced: str | None