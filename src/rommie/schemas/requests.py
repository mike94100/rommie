"""Download Request API schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RequestCreate(BaseModel):
    """Create download request."""

    model_config = ConfigDict(from_attributes=True)

    game_id: str | None = None
    game_name: str = Field(..., min_length=1, max_length=255)
    game_console: str = Field(..., min_length=1, max_length=100)
    game_hashes: dict[str, str] = Field(default_factory=dict)
    source_id: str | None = None
    priority: int = Field(5, ge=1, le=10)


class RequestUpdate(BaseModel):
    """Update download request (admin)."""

    model_config = ConfigDict(from_attributes=True)

    # Admin decisions only — system-driven states (DOWNLOADING/COMPLETED/…)
    # are set by download tasks, never accepted from clients.
    status: Literal["PENDING", "APPROVED", "DENIED"] | None = None
    priority: int | None = Field(None, ge=1, le=10)
    admin_notes: str | None = None


class RequestCandidate(BaseModel):
    """A parked download candidate awaiting manual admin selection."""

    model_config = ConfigDict(from_attributes=True)

    source_id: str
    source_type: str
    game_name: str
    game_console: str
    download_url: str
    hashes: dict[str, str] = Field(default_factory=dict)
    file_size: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RequestSelectCandidate(BaseModel):
    """Admin selection of a parked candidate."""

    model_config = ConfigDict(from_attributes=True)

    candidate_index: int = Field(..., ge=0)


class RequestResponse(BaseModel):
    """Download request response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    game_id: str | None
    game_name: str
    game_console: str
    game_hashes: dict[str, str]
    source_id: str | None
    source_url: str | None
    status: str
    candidates: list[RequestCandidate] = Field(default_factory=list)
    priority: int
    requested_at: datetime
    approved_at: datetime | None
    approved_by: UUID | None
    completed_at: datetime | None
    error_message: str | None
    celery_task_id: str | None


class RequestListResponse(BaseModel):
    """Paginated request list."""

    model_config = ConfigDict(from_attributes=True)

    total: int
    limit: int
    offset: int
    requests: list[RequestResponse]
