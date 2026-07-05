"""Video and generated-asset persistence models."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Float,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
    restrict_foreign_key,
)

if TYPE_CHECKING:
    from backend.app.infrastructure.database.models.job import Job
    from backend.app.infrastructure.database.models.project import Project
    from backend.app.infrastructure.database.models.transcript import Transcript

ASSET_TYPES = ("waveform", "thumbnail", "subtitle", "audio", "preview")


class Video(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """An imported source video with its probed media metadata."""

    __tablename__ = "videos"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "checksum", name="uq_videos_project_id_checksum"
        ),
        Index("ix_videos_checksum", "checksum"),
    )

    project_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("projects.id"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(), nullable=False)
    source_path: Mapped[str] = mapped_column(String(), nullable=False)
    width: Mapped[int] = mapped_column(Integer(), nullable=False)
    height: Mapped[int] = mapped_column(Integer(), nullable=False)
    fps: Mapped[float] = mapped_column(Float(), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    video_codec: Mapped[str] = mapped_column(String(), nullable=False)
    audio_codec: Mapped[str | None] = mapped_column(String(), nullable=True)
    checksum: Mapped[str] = mapped_column(String(), nullable=False)

    project: Mapped["Project"] = relationship(back_populates="videos")
    jobs: Mapped[list["Job"]] = relationship(back_populates="video")
    transcripts: Mapped[list["Transcript"]] = relationship(back_populates="video")
    assets: Mapped[list["Asset"]] = relationship(back_populates="video")


class Asset(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A generated file tracked for a video (part 19, assets)."""

    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('waveform', 'thumbnail', 'subtitle', 'audio', 'preview')",
            name="ck_assets_asset_type",
        ),
        Index("ix_assets_video_id", "video_id"),
    )

    video_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("videos.id"), nullable=False
    )
    asset_type: Mapped[str] = mapped_column(String(), nullable=False)
    file_path: Mapped[str] = mapped_column(String(), nullable=False)

    video: Mapped["Video"] = relationship(back_populates="assets")
