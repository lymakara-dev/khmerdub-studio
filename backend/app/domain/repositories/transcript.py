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

    @abstractmethod
    def assign_speakers(
        self, assignments: Sequence[tuple[UUID, UUID | None]]
    ) -> None:
        """Batch-update segments' ``speaker_id`` to the given pairs.

        Each pair is ``(segment_id, speaker_id)``; ``speaker_id`` may be
        ``None`` to clear a segment's assignment. Runs inside whatever
        transaction the caller opened (no ``session_scope()`` of its own),
        mirroring ``add_segments``/``save_speaker``.

        **Re-run ordering (ADR-0012)**: ``transcript_segments.speaker_id``
        is an ``ON DELETE RESTRICT`` foreign key onto ``speakers.id``
        (part 19/11's RESTRICT-everywhere convention). A caller replacing
        a transcript's speaker set on a re-run must call this method to
        null every affected segment's ``speaker_id`` *before* calling
        :meth:`delete_speakers_for_transcript` — deleting the stale
        speakers first raises ``IntegrityError``.
        """

    @abstractmethod
    def delete_speakers_for_transcript(self, transcript_id: UUID) -> None:
        """Bulk-delete every speaker row for a transcript.

        **Ordering requirement**: callers MUST have already nulled every
        affected segment's ``speaker_id`` via :meth:`assign_speakers`, in
        the same transaction, before calling this method — see that
        method's docstring. Deleting speakers while a segment still
        points at one of them violates the ``ON DELETE RESTRICT``
        foreign key and raises ``IntegrityError``.
        """
