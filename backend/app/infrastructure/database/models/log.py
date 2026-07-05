"""Structured log persistence model."""

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
)


class LogEntry(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A structured application event record (part 19, logs)."""

    __tablename__ = "logs"
    __table_args__ = (Index("ix_logs_created_at", "created_at"),)

    severity: Mapped[str] = mapped_column(String(), nullable=False)
    category: Mapped[str] = mapped_column(String(), nullable=False)
    source: Mapped[str] = mapped_column(String(), nullable=False)
    message: Mapped[str] = mapped_column(Text(), nullable=False)
    context_json: Mapped[str | None] = mapped_column(Text(), nullable=True)
