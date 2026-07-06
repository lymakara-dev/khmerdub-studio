"""Transcript, segment, and speaker domain entities."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Transcript:
    """Speech-recognition provider output for a video (part 19 ERD)."""

    video_id: UUID
    provider: str
    language: str
    raw_json: str
    confidence: float | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Speaker:
    """A diarized speaker detected within a transcript."""

    transcript_id: UUID
    label: str
    estimated_gender: str | None = None
    confidence: float | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    """A timestamped span of recognized speech within a transcript."""

    transcript_id: UUID
    sequence: int
    start_ms: int
    end_ms: int
    text: str
    speaker_id: UUID | None = None
    confidence: float | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
