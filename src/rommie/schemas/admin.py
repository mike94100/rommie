"""Admin API schemas."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserListResponse(BaseModel):
    """User list response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str | None
    avatar_url: str | None
    role: str
    oidc_subject: str | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserUpdate(BaseModel):
    """Update user (admin)."""

    model_config = ConfigDict(from_attributes=True)

    role: Literal["admin", "user"] | None = None
    is_active: bool | None = None


class SettingsFieldResponse(BaseModel):
    """One settings value with its editability."""

    value: Any = None
    locked: bool
    secret: bool


class AdminSettingsResponse(BaseModel):
    """Current settings keyed by dotted path (e.g. ``app.name``)."""

    fields: dict[str, SettingsFieldResponse]
    config_path: str | None
    writable: bool


class SettingsUpdateRequest(BaseModel):
    """Partial settings update keyed by dotted path."""

    updates: dict[str, Any]


class StatsResponse(BaseModel):
    """System statistics."""

    model_config = ConfigDict(from_attributes=True)

    total_users: int
    active_users: int
    total_games: int
    total_requests: int
    pending_requests: int
    completed_downloads: int
    failed_downloads: int
    total_download_size: int
    disk_usage: dict[str, Any]
    database_size: int
    cache_size: int
