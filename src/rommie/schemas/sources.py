"""Download Source API schemas."""

from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class SourceCreate(BaseModel):
    """Create download source."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=100)
    type: str = Field(..., pattern="^(http|torrent)$")
    enabled: bool = False
    priority: int = Field(10, ge=1)
    config: dict[str, Any] = Field(default_factory=dict)


class SourceUpdate(BaseModel):
    """Update download source."""
    model_config = ConfigDict(from_attributes=True)
    
    name: str | None = Field(None, min_length=1, max_length=100)
    enabled: bool | None = None
    priority: int | None = Field(None, ge=1)
    config: dict[str, Any] | None = None


class SourceResponse(BaseModel):
    """Download source response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    type: str
    enabled: bool
    priority: int
    config: dict[str, Any]
    last_checked: str | None
    health_status: str
    created_at: str
    updated_at: str


class SourceTestResponse(BaseModel):
    """Source connectivity test response."""
    model_config = ConfigDict(from_attributes=True)
    
    success: bool
    message: str
    latency_ms: int | None = None