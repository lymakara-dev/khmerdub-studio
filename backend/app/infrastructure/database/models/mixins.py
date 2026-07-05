"""Shared column mixins for persistence models."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Uuid
from sqlalchemy.orm import Mapped, mapped_column


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def restrict_foreign_key(target: str) -> ForeignKey:
    """Build a foreign key with the schema-wide delete and update rules.

    Part 19 (Constraints) requires cascade updates and restricted deletes;
    restricting every delete is the conservative superset of "restrict
    deletes on active jobs" and matches part 11's rule that user data is
    never deleted automatically.
    """
    return ForeignKey(target, ondelete="RESTRICT", onupdate="CASCADE")


class UuidPrimaryKeyMixin:
    """UUID primary key shared by all tables (part 19, Naming Rules)."""

    id: Mapped[UUID] = mapped_column(
        Uuid(), primary_key=True, default=uuid4, sort_order=-10
    )


class TimestampMixin:
    """Creation and modification timestamps required on every table."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, sort_order=90
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        sort_order=91,
    )
