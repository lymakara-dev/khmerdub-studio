"""Transcript read use cases (part 20 accepted extension; ADR-0011/ADR-0012)."""

from uuid import UUID

from backend.app.application.errors import TranscriptNotFoundError, VideoNotFoundError
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import Translation
from backend.app.infrastructure.database.repositories import (
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope


def list_transcripts(video_id: UUID) -> list[Transcript]:
    """Return a video's transcripts ordered by creation time.

    Backs ``GET /transcripts?video_id=`` (ADR-0011). Raises
    :class:`VideoNotFoundError` if ``video_id`` does not reference an
    existing video. A video whose job hasn't reached
    ``speech_recognition`` yet, or a silent video, legitimately has zero
    transcripts — that is a normal empty list, not an error.
    """
    with session_scope() as session:
        video_exists = SqliteVideoRepository(session).get(video_id) is not None
        transcripts = (
            SqliteTranscriptRepository(session).list_for_video(video_id)
            if video_exists
            else []
        )
    if not video_exists:
        raise VideoNotFoundError(video_id)
    return transcripts


def get_transcript(transcript_id: UUID) -> Transcript:
    """Return the stored transcript with the supplied identifier."""
    with session_scope() as session:
        transcript = SqliteTranscriptRepository(session).get(transcript_id)
    if transcript is None:
        raise TranscriptNotFoundError(transcript_id)
    return transcript


def list_transcript_segments(transcript_id: UUID) -> list[TranscriptSegment]:
    """Return a transcript's segments ordered by sequence.

    Backs ``GET /transcripts/{id}/segments`` (ADR-0011). Raises
    :class:`TranscriptNotFoundError` if ``transcript_id`` does not
    reference an existing transcript.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcript_exists = repository.get(transcript_id) is not None
        segments = repository.list_segments(transcript_id) if transcript_exists else []
    if not transcript_exists:
        raise TranscriptNotFoundError(transcript_id)
    return segments


def list_transcript_speakers(transcript_id: UUID) -> list[Speaker]:
    """Return a transcript's speakers ordered by label.

    Backs ``GET /transcripts/{id}/speakers`` (ADR-0012). Raises
    :class:`TranscriptNotFoundError` if ``transcript_id`` does not
    reference an existing transcript. A transcript whose job hasn't
    reached ``speaker_detection`` yet legitimately has zero speakers —
    that is a normal empty list, not an error.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcript_exists = repository.get(transcript_id) is not None
        speakers = repository.list_speakers(transcript_id) if transcript_exists else []
    if not transcript_exists:
        raise TranscriptNotFoundError(transcript_id)
    return speakers


def list_transcript_translations(transcript_id: UUID) -> list[Translation]:
    """Return a transcript's translations ordered by creation time.

    Backs ``GET /transcripts/{id}/translations`` (ADR-0013). Raises
    :class:`TranscriptNotFoundError` if ``transcript_id`` does not
    reference an existing transcript. A transcript whose job hasn't
    reached ``translation`` yet legitimately has zero translations —
    that is a normal empty list, not an error.
    """
    with session_scope() as session:
        transcript = SqliteTranscriptRepository(session).get(transcript_id)
        transcript_exists = transcript is not None
        translations = (
            SqliteTranslationRepository(session).list_for_transcript(transcript_id)
            if transcript_exists
            else []
        )
    if not transcript_exists:
        raise TranscriptNotFoundError(transcript_id)
    return translations
