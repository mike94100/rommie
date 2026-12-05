"""Admin API schemas."""

from typing import Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from uuid import UUID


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
    
    role: str | None = None  # admin | user
    is_active: bool | None = None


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