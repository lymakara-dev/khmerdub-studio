"""Project persistence model."""

from typing import TYPE_CHECKING

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
)

if TYPE_CHECKING:
    from backend.app.infrastructure.database.models.setting import Setting
    from backend.app.infrastructure.database.models.video import Video


class Project(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A dubbing project grouping imported videos and scoped settings."""

    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(), nullable=False, index=True)
    root_path: Mapped[str] = mapped_column(String(), nullable=False)
    description: Mapped[str | None] = mapped_column(Text(), nullable=True)
    thumbnail_path: Mapped[str | None] = mapped_column(String(), nullable=True)

    videos: Mapped[list["Video"]] = relationship(back_populates="project")
    settings: Mapped[list["Setting"]] = relationship(back_populates="project")
