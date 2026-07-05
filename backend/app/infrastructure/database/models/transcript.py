"""Transcript, segment, and speaker persistence models."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Float,
    Index,
    Integer,
    String,
    Text,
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
    from backend.app.infrastructure.database.models.translation import (
        Translation,
        VoiceAssignment,
    )
    from backend.app.infrastructure.database.models.video import Video


class Transcript(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Speech-recognition provider output for a video (part 19 ERD)."""

    __tablename__ = "transcripts"
    __table_args__ = (Index("ix_transcripts_video_id", "video_id"),)

    video_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("videos.id"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(), nullable=False)
    language: Mapped[str] = mapped_column(String(), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float(), nullable=True)
    raw_json: Mapped[str] = mapped_column(Text(), nullable=False)

    video: Mapped["Video"] = relationship(back_populates="transcripts")
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="transcript"
    )
    speakers: Mapped[list["Speaker"]] = relationship(back_populates="transcript")
    translations: Mapped[list["Translation"]] = relationship(
        back_populates="transcript"
    )


class Speaker(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A diarized speaker detected within a transcript."""

    __tablename__ = "speakers"
    __table_args__ = (
        UniqueConstraint(
            "transcript_id", "label", name="uq_speakers_transcript_id_label"
        ),
    )

    transcript_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("transcripts.id"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(), nullable=False)
    estimated_gender: Mapped[str | None] = mapped_column(String(), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float(), nullable=True)

    transcript: Mapped["Transcript"] = relationship(back_populates="speakers")
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="speaker"
    )
    voice_assignments: Mapped[list["VoiceAssignment"]] = relationship(
        back_populates="speaker"
    )


class TranscriptSegment(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A timestamped span of recognized speech within a transcript."""

    __tablename__ = "transcript_segments"
    __table_args__ = (
        Index(
            "ix_transcript_segments_transcript_id_sequence",
            "transcript_id",
            "sequence",
        ),
        Index("ix_transcript_segments_speaker_id", "speaker_id"),
    )

    transcript_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("transcripts.id"), nullable=False
    )
    speaker_id: Mapped[UUID | None] = mapped_column(
        Uuid(), restrict_foreign_key("speakers.id"), nullable=True
    )
    sequence: Mapped[int] = mapped_column(Integer(), nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float(), nullable=True)

    transcript: Mapped["Transcript"] = relationship(back_populates="segments")
    speaker: Mapped["Speaker | None"] = relationship(back_populates="segments")
