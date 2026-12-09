"""RomM Game models."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Index, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from rommie.database import Base

if TYPE_CHECKING:
    from rommie.models.download import DownloadRequest


class RomMGame(Base):
    """Cached RomM game data."""

    __tablename__ = "romm_games"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # RomM ID
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    console: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    region: Mapped[str | None] = mapped_column(String(50), nullable=True)
    developer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    release_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    genre: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    players: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Hashes (all stored)
    crc32: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    md5: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    sha1: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)

    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    media: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)

    # Metadata provider links
    metadata_links: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, nullable=False)
    # e.g., {"igdb": "12345", "thegamesdb": "67890", "screen_scraper": "abcde"}

    # DAT naming
    dat_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dat_source: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # no-intro | redump | tosec

    last_synced: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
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
        back_populates="game", lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<RomMGame(id={self.id}, name={self.name}, console={self.console})>"


class RomMSyncLog(Base):
    """RomM sync operation log."""

    __tablename__ = "romm_sync_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sync_type: Mapped[str] = mapped_column(
        SQLEnum("full", "incremental", "manual", "event_driven", name="sync_type"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        SQLEnum("started", "completed", "failed", name="sync_status"),
        nullable=False,
    )
    games_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    games_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    games_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<RomMSyncLog(id={self.id}, type={self.sync_type}, status={self.status})>"


# Indexes
Index("ix_romm_games_console_name", RomMGame.console, RomMGame.name)
Index("ix_romm_games_hashes", RomMGame.crc32, RomMGame.md5, RomMGame.sha1, RomMGame.sha256)
Index("ix_romm_sync_log_started", RomMSyncLog.started_at)
