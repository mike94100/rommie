"""Search cache model."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from rommie.database import Base


class SearchCache(Base):
    """Cached search results from external APIs."""

    __tablename__ = "search_cache"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)  # e.g., "playmatch:zelda:nes"
    source: Mapped[str] = mapped_column(
        SQLEnum("playmatch", "hasheous", name="search_source"),
        nullable=False,
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    results: Mapped[list[dict]] = mapped_column(JSONB, default=list, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<SearchCache(key={self.key}, source={self.source}, expires={self.expires_at})>"


# Indexes
Index("ix_search_cache_source_expires", SearchCache.source, SearchCache.expires_at)
