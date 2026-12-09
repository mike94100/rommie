"""Notification log model."""

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rommie.database import Base

if TYPE_CHECKING:
    from rommie.models.user import User


class NotificationLog(Base):
    """Notification delivery log."""

    __tablename__ = "notification_log"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    event_type: Mapped[str] = mapped_column(
        SQLEnum(
            "request_created",
            "request_approved",
            "request_denied",
            "download_started",
            "download_completed",
            "download_failed",
            "romm_sync_completed",
            "romm_sync_failed",
            "source_health_degraded",
            name="notification_event",
        ),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    notify_type: Mapped[str] = mapped_column(
        SQLEnum("info", "success", "warning", "failure", name="notify_type"),
        default="info",
        nullable=False,
    )
    apprise_urls: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        SQLEnum("pending", "sent", "failed", name="notification_status"),
        default="pending",
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    # Relationships
    user: Mapped["User"] = relationship(lazy="selectin")

    def __repr__(self) -> str:
        return f"<NotificationLog(id={self.id}, event={self.event_type}, status={self.status})>"


# Indexes
Index("ix_notification_log_event_created", NotificationLog.event_type, NotificationLog.created_at)
Index("ix_notification_log_user_status", NotificationLog.user_id, NotificationLog.status)
