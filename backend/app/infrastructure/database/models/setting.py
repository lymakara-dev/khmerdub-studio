"""Settings persistence model."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
    restrict_foreign_key,
)

if TYPE_CHECKING:
    from backend.app.infrastructure.database.models.project import Project


class Setting(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A typed configuration value with global or project scope.

    Scope is encoded by ``project_id``: NULL means global scope and a
    project reference means project scope (part 19, settings).
    """

    __tablename__ = "settings"
    __table_args__ = (
        Index("ix_settings_project_id", "project_id"),
        Index("ix_settings_key", "key"),
    )

    project_id: Mapped[UUID | None] = mapped_column(
        Uuid(), restrict_foreign_key("projects.id"), nullable=True
    )
    key: Mapped[str] = mapped_column(String(), nullable=False)
    value: Mapped[str] = mapped_column(Text(), nullable=False)
    value_type: Mapped[str] = mapped_column(String(), nullable=False)

    project: Mapped["Project | None"] = relationship(back_populates="settings")
