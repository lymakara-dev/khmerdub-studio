"""Cache-entry persistence model."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
)

CACHE_TYPES = ("transcript", "translation", "tts", "metadata")


class CacheEntry(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A reusable AI result keyed for lookup (part 19, cache_entries)."""

    __tablename__ = "cache_entries"
    __table_args__ = (
        UniqueConstraint("cache_key", name="uq_cache_entries_cache_key"),
        CheckConstraint(
            "cache_type IN ('transcript', 'translation', 'tts', 'metadata')",
            name="ck_cache_entries_cache_type",
        ),
        Index("ix_cache_entries_expires_at", "expires_at"),
    )

    cache_key: Mapped[str] = mapped_column(String(), nullable=False)
    cache_type: Mapped[str] = mapped_column(String(), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(), nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(), nullable=True)
    payload: Mapped[str | None] = mapped_column(Text(), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
