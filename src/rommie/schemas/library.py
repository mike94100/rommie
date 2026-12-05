"""Library API schemas."""

from typing import Any
from pydantic import BaseModel, ConfigDict


class LibraryGameResponse(BaseModel):
    """Game in library response."""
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


class LibraryResponse(BaseModel):
    """Paginated library response."""
    model_config = ConfigDict(from_attributes=True)
    
    total: int
    limit: int
    offset: int
    games: list[LibraryGameResponse]


class SyncRequest(BaseModel):
    """Sync request."""
    sync_type: str = "incremental"  # full | incremental | manual


class SyncResponse(BaseModel):
    """Sync response."""
    model_config = ConfigDict(from_attributes=True)
    
    status: str
    message: str
    sync_type: str
    games_added: int = 0
    games_updated: int = 0
    games_removed: int = 0