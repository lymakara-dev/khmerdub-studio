"""SQLite implementation of the transcript repository."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select, update

from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.repositories.transcript import TranscriptRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository
from backend.app.infrastructure.database.repositories.deletion import (
    delete_transcript_subtrees,
)


def _to_domain(model: models.Transcript) -> Transcript:
    """Map a transcript row to its domain entity."""
    return Transcript(
        video_id=model.video_id,
        provider=model.provider,
        language=model.language,
        raw_json=model.raw_json,
        confidence=model.confidence,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _segment_to_domain(model: models.TranscriptSegment) -> TranscriptSegment:
    """Map a transcript-segment row to its domain entity."""
    return TranscriptSegment(
        transcript_id=model.transcript_id,
        sequence=model.sequence,
        start_ms=model.start_ms,
        end_ms=model.end_ms,
        text=model.text,
        speaker_id=model.speaker_id,
        confidence=model.confidence,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _speaker_to_domain(model: models.Speaker) -> Speaker:
    """Map a speaker row to its domain entity."""
    return Speaker(
        transcript_id=model.transcript_id,
        label=model.label,
        estimated_gender=model.estimated_gender,
        confidence=model.confidence,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqliteTranscriptRepository(SqliteRepository, TranscriptRepository):
    """SQLite-backed persistence for the transcript aggregate."""

    def save(self, transcript: Transcript) -> Transcript:
        """Insert or update a transcript and return the persisted state."""
        model = self._session.get(models.Transcript, transcript.id)
        if model is None:
            model = models.Transcript(id=transcript.id)
            self._session.add(model)
        model.video_id = transcript.video_id
        model.provider = transcript.provider
        model.language = transcript.language
        model.confidence = transcript.confidence
        model.raw_json = transcript.raw_json
        self._session.flush()
        return _to_domain(model)

    def get(self, transcript_id: UUID) -> Transcript | None:
        """Return the transcript with the given identifier, if present."""
        model = self._session.get(models.Transcript, transcript_id)
        return None if model is None else _to_domain(model)

    def list_for_video(self, video_id: UUID) -> list[Transcript]:
        """Return a video's transcripts ordered by creation time."""
        statement = (
            select(models.Transcript)
            .where(models.Transcript.video_id == video_id)
            .order_by(models.Transcript.created_at, models.Transcript.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def delete(self, transcript_id: UUID) -> None:
        """Delete a transcript and all dependent rows in dependency order."""
        transcript_ids = select(models.Transcript.id).where(
            models.Transcript.id == transcript_id
        )
        delete_transcript_subtrees(self._session, transcript_ids)
        self._session.flush()

    def add_segments(
        self, segments: Sequence[TranscriptSegment]
    ) -> list[TranscriptSegment]:
        """Insert a batch of segments in one flush (batch insert)."""
        rows = [
            models.TranscriptSegment(
                id=segment.id,
                transcript_id=segment.transcript_id,
                speaker_id=segment.speaker_id,
                sequence=segment.sequence,
                start_ms=segment.start_ms,
                end_ms=segment.end_ms,
                text=segment.text,
                confidence=segment.confidence,
            )
            for segment in segments
        ]
        self._session.add_all(rows)
        self._session.flush()
        return [_segment_to_domain(model) for model in rows]

    def list_segments(self, transcript_id: UUID) -> list[TranscriptSegment]:
        """Return a transcript's segments ordered by sequence."""
        statement = (
            select(models.TranscriptSegment)
            .where(models.TranscriptSegment.transcript_id == transcript_id)
            .order_by(models.TranscriptSegment.sequence)
        )
        return [
            _segment_to_domain(model) for model in self._session.scalars(statement)
        ]

    def save_speaker(self, speaker: Speaker) -> Speaker:
        """Insert or update a speaker and return the persisted state."""
        model = self._session.get(models.Speaker, speaker.id)
        if model is None:
            model = models.Speaker(id=speaker.id)
            self._session.add(model)
        model.transcript_id = speaker.transcript_id
        model.label = speaker.label
        model.estimated_gender = speaker.estimated_gender
        model.confidence = speaker.confidence
        self._session.flush()
        return _speaker_to_domain(model)

    def list_speakers(self, transcript_id: UUID) -> list[Speaker]:
        """Return a transcript's speakers ordered by label."""
        statement = (
            select(models.Speaker)
            .where(models.Speaker.transcript_id == transcript_id)
            .order_by(models.Speaker.label)
        )
        return [
            _speaker_to_domain(model) for model in self._session.scalars(statement)
        ]

    def assign_speakers(
        self, assignments: Sequence[tuple[UUID, UUID | None]]
    ) -> None:
        """Batch-update segments' ``speaker_id`` to the given pairs.

        See the abstract method's docstring for the re-run ordering
        requirement (``ON DELETE RESTRICT`` onto ``speakers.id``): callers
        must invoke this to null affected segments' ``speaker_id`` before
        :meth:`delete_speakers_for_transcript`.
        """
        for segment_id, speaker_id in assignments:
            self._session.execute(
                update(models.TranscriptSegment)
                .where(models.TranscriptSegment.id == segment_id)
                .values(speaker_id=speaker_id)
            )
        self._session.flush()

    def delete_speakers_for_transcript(self, transcript_id: UUID) -> None:
        """Bulk-delete every speaker row for a transcript.

        Caller must have already nulled every affected segment's
        ``speaker_id`` via :meth:`assign_speakers` in the same
        transaction — see that method's docstring; this is an
        ``ON DELETE RESTRICT`` foreign key.
        """
        self._session.execute(
            delete(models.Speaker).where(
                models.Speaker.transcript_id == transcript_id
            )
        )
        self._session.flush()
