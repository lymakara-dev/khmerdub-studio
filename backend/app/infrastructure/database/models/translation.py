"""Translation, voice-assignment, and TTS-output persistence models."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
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
    from backend.app.infrastructure.database.models.transcript import (
        Speaker,
        Transcript,
    )


class Translation(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Translated text produced for one transcript segment (part 19 ERD).

    ``segment_id`` (ADR-0013) links a translation back to the segment it
    was produced from — the schema gap the Phase 11 migration resolved;
    downstream phases (Audio Alignment, Rendering) need it to place
    translated/dubbed content at its original timing. No SQLAlchemy
    ``relationship()`` is declared for it: nothing yet needs to navigate
    ``Translation.segment`` (unlike ``transcript``, which the existing
    read API already traverses), so a plain FK column is the minimal,
    defensible shape for this phase.
    """

    __tablename__ = "translations"
    __table_args__ = (
        UniqueConstraint("segment_id", name="uq_translations_segment_id"),
        Index("ix_translations_transcript_id", "transcript_id"),
        Index("ix_translations_provider", "provider"),
    )

    transcript_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("transcripts.id"), nullable=False
    )
    segment_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("transcript_segments.id"), nullable=False
    )
    source_text: Mapped[str] = mapped_column(Text(), nullable=False)
    translated_text: Mapped[str] = mapped_column(Text(), nullable=False)
    provider: Mapped[str] = mapped_column(String(), nullable=False)
    reviewed: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    glossary_version: Mapped[str | None] = mapped_column(String(), nullable=True)

    transcript: Mapped["Transcript"] = relationship(back_populates="translations")
    tts_outputs: Mapped[list["TtsOutput"]] = relationship(
        back_populates="translation"
    )


class VoiceAssignment(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """A synthesized voice configured for a diarized speaker."""

    __tablename__ = "voice_assignments"
    __table_args__ = (Index("ix_voice_assignments_speaker_id", "speaker_id"),)

    speaker_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("speakers.id"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(), nullable=False)
    voice_name: Mapped[str] = mapped_column(String(), nullable=False)
    pitch: Mapped[float | None] = mapped_column(Float(), nullable=True)
    speed: Mapped[float | None] = mapped_column(Float(), nullable=True)

    speaker: Mapped["Speaker"] = relationship(back_populates="voice_assignments")


class TtsOutput(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """Generated speech audio metadata for a translation."""

    __tablename__ = "tts_outputs"
    __table_args__ = (Index("ix_tts_outputs_translation_id", "translation_id"),)

    translation_id: Mapped[UUID] = mapped_column(
        Uuid(), restrict_foreign_key("translations.id"), nullable=False
    )
    audio_path: Mapped[str] = mapped_column(String(), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    checksum: Mapped[str] = mapped_column(String(), nullable=False)

    translation: Mapped["Translation"] = relationship(back_populates="tts_outputs")
