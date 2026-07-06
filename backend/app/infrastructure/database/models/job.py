"""Job, checkpoint, and render-job persistence models."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, Float, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models.mixins import (
    TimestampMixin,
    UuidPrimaryKeyMixin,
    restrict_foreign_key,
)

if TYPE_CHECKING:
    from backend.app.infrastructure.database.models.video import Video


class Job(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A pipeline execution tracked for a video (part 19, jobs)."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_video_id", "video_id"),
        Index("ix_jobs_status", "status"),
        Index("ix_jobs_stage", "stage"),
        Index("ix_jobs_priority", "priority"),
    )

    video_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("videos.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(), nullable=False)
    stage: Mapped[str] = mapped_column(String(), nullable=False)
    progress: Mapped[float] = mapped_column(Float(), nullable=False, default=0.0)
    # Python-side default only (ADR-0008: priority "normal" = 10); no schema
    # migration is required since SQLAlchemy applies this at INSERT time
    # rather than as a DDL DEFAULT constraint.
    priority: Mapped[int] = mapped_column(Integer(), nullable=False, default=10)
    retry_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text(), nullable=True)

    video: Mapped["Video"] = relationship(back_populates="jobs")
    stage_checkpoints: Mapped[list["StageCheckpoint"]] = relationship(
        back_populates="job"
    )
    render_jobs: Mapped[list["RenderJob"]] = relationship(back_populates="job")


class StageCheckpoint(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Resumable progress for one pipeline stage of a job."""

    __tablename__ = "stage_checkpoints"
    __table_args__ = (Index("ix_stage_checkpoints_job_id_stage", "job_id", "stage"),)

    job_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("jobs.id"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(), nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text(), nullable=True)

    job: Mapped["Job"] = relationship(back_populates="stage_checkpoints")


class RenderJob(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A video export execution tracked for a job (part 19, render_jobs)."""

    __tablename__ = "render_jobs"
    __table_args__ = (Index("ix_render_jobs_job_id", "job_id"),)

    job_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("jobs.id"), nullable=False
    )
    encoder: Mapped[str] = mapped_column(String(), nullable=False)
    preset: Mapped[str] = mapped_column(String(), nullable=False)
    output_path: Mapped[str] = mapped_column(String(), nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    render_duration_ms: Mapped[int | None] = mapped_column(Integer(), nullable=True)

    job: Mapped["Job"] = relationship(back_populates="render_jobs")
