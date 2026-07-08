"""Translation, voice-assignment, and TTS-output domain entities."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Translation:
    """Translated text produced for one transcript segment (part 19 ERD).

    ``segment_id`` (ADR-0013) is the segment this translation belongs to
    — required, no default, since Phase 11 is the first phase to ever
    write a ``Translation`` row, so no existing data needs a default.
    """

    transcript_id: UUID
    segment_id: UUID
    source_text: str
    translated_text: str
    provider: str
    reviewed: bool = False
    glossary_version: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class VoiceAssignment:
    """A synthesized voice configured for a diarized speaker."""

    speaker_id: UUID
    provider: str
    voice_name: str
    pitch: float | None = None
    speed: float | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TtsOutput:
    """Generated speech audio metadata for a translation."""

    translation_id: UUID
    audio_path: str
    duration_ms: int
    checksum: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
