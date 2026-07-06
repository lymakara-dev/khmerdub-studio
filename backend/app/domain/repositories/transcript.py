"""Transcript repository interface."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID

from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)


class TranscriptRepository(ABC):
    """Persistence boundary for the transcript aggregate.

    Covers transcripts, their timestamped segments, and their diarized
    speakers (part 19 ERD: transcripts own segments and speakers).
    """

    @abstractmethod
    def save(self, transcript: Transcript) -> Transcript:
        """Insert or update a transcript and return the persisted state."""

    @abstractmethod
    def get(self, transcript_id: UUID) -> Transcript | None:
        """Return the transcript with the given identifier, if present."""

    @abstractmethod
    def list_for_video(self, video_id: UUID) -> list[Transcript]:
        """Return a video's transcripts ordered by creation time."""

    @abstractmethod
    def delete(self, transcript_id: UUID) -> None:
        """Delete a transcript and all dependent rows in dependency order.

        The operation is a no-op when the transcript does not exist.
        """

    @abstractmethod
    def add_segments(
        self, segments: Sequence[TranscriptSegment]
    ) -> list[TranscriptSegment]:
        """Insert a batch of segments in one flush (batch insert)."""

    @abstractmethod
    def list_segments(self, transcript_id: UUID) -> list[TranscriptSegment]:
        """Return a transcript's segments ordered by sequence."""

    @abstractmethod
    def save_speaker(self, speaker: Speaker) -> Speaker:
        """Insert or update a speaker and return the persisted state."""

    @abstractmethod
    def list_speakers(self, transcript_id: UUID) -> list[Speaker]:
        """Return a transcript's speakers ordered by label."""
