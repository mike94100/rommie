"""Download Job API schemas."""

from typing import Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict
from uuid import UUID


class DownloadJobResponse(BaseModel):
    """Download job response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    request_id: UUID
    source: str
    url: str
    destination_path: str
    staging_path: str
    progress: int
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    bytes_downloaded: int
    total_bytes: int
    expected_hashes: dict[str, str]
    actual_hashes: dict[str, str] | None
    hash_verified: bool
    error_message: str | None


class DownloadProgressResponse(BaseModel):
    """Download progress for SSE."""
    model_config = ConfigDict(from_attributes=True)
    
    job_id: UUID
    progress: int
    status: str
    bytes_downloaded: int
    total_bytes: int
    speed_bps: float | None = None
    eta_seconds: int | None = None