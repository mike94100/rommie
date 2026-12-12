"""Seed-attempt models: matching an existing RomM ROM to a Minerva torrent."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from rommie.database import Base


class SeedAttempt(Base):
    """One attempt to seed an existing library ROM via a Minerva torrent."""

    __tablename__ = "seed_attempts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    game_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    state: Mapped[str] = mapped_column(
        SQLEnum(
            "checking",
            "matched",
            "mismatched",
            "linked",
            "separated",
            "aborted",
            "failed",
            name="seed_attempt_state",
        ),
        default="checking",
        nullable=False,
        index=True,
    )
    torrent_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    candidate_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    torrent_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    library_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_hashes: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    actual_hashes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    recheck_progress: Mapped[float | None] = mapped_column(nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    def __repr__(self) -> str:
        return f"<SeedAttempt(id={self.id}, game={self.game_id}, state={self.state})>"


Index("ix_seed_attempts_game_created", SeedAttempt.game_id, SeedAttempt.created_at)
