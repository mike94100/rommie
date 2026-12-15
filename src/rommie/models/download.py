"""Download-related models."""

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rommie.database import Base

if TYPE_CHECKING:
    from rommie.models.romm_game import RomMGame
    from rommie.models.user import User


class DownloadSource(Base):
    """Download source configuration."""

    __tablename__ = "download_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(
        SQLEnum("http", "torrent", name="source_type"),
        nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(default=False, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    last_checked: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    health_status: Mapped[str] = mapped_column(
        SQLEnum("healthy", "degraded", "down", name="source_health"),
        default="healthy",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    download_requests: Mapped[list["DownloadRequest"]] = relationship(
        back_populates="source", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<DownloadSource(id={self.id}, name={self.name}, enabled={self.enabled})>"


class DownloadRequest(Base):
    """User request for a game download."""

    __tablename__ = "download_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    game_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("romm_games.id"), nullable=True, index=True
    )
    game_name: Mapped[str] = mapped_column(String(255), nullable=False)
    game_console: Mapped[str] = mapped_column(String(100), nullable=False)
    game_hashes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    source_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("download_sources.id"), nullable=True
    )
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        SQLEnum(
            "PENDING",
            "APPROVED",
            "AWAITING_SELECTION",
            "DENIED",
            "DOWNLOADING",
            "COMPLETED",
            "FAILED",
            name="request_status",
        ),
        default="PENDING",
        nullable=False,
        index=True,
    )
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="download_requests",
        lazy="selectin",
    )
    game: Mapped["RomMGame | None"] = relationship(
        "RomMGame",
        foreign_keys=[game_id],
        back_populates="download_requests",
        lazy="selectin",
    )
    approver: Mapped["User"] = relationship(
        "User",
        foreign_keys=[approved_by],
        back_populates="approved_requests",
        lazy="selectin",
    )
    source: Mapped["DownloadSource"] = relationship(
        back_populates="download_requests", lazy="selectin"
    )
    download_jobs: Mapped[list["DownloadJob"]] = relationship(
        back_populates="request", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<DownloadRequest(id={self.id}, game={self.game_name}, status={self.status})>"


class DownloadJob(Base):
    """Actual download job execution."""

    __tablename__ = "download_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("download_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source: Mapped[str] = mapped_column(
        SQLEnum("http", "torrent", name="job_source"),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    destination_path: Mapped[str] = mapped_column(Text, nullable=False)
    staging_path: Mapped[str] = mapped_column(Text, nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(
        SQLEnum(
            "QUEUED", "DOWNLOADING", "VERIFYING", "MOVING", "COMPLETED", "FAILED", name="job_status"
        ),
        default="QUEUED",
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bytes_downloaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_hashes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    actual_hashes: Mapped[dict[str, str] | None] = mapped_column(JSONB, nullable=True)
    hash_verified: Mapped[bool] = mapped_column(default=False, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    request: Mapped["DownloadRequest"] = relationship(
        back_populates="download_jobs", lazy="selectin"
    )

    def __repr__(self) -> str:
        return (
            f"<DownloadJob(id={self.id}, request={self.request_id}, "
            f"status={self.status}, progress={self.progress}%)>"
        )


# Indexes
Index("ix_download_requests_user_status", DownloadRequest.user_id, DownloadRequest.status)
Index("ix_download_jobs_request_status", DownloadJob.request_id, DownloadJob.status)
