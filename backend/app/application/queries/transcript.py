"""Transcript read use cases (part 20 accepted extension; ADR-0011/ADR-0012)."""

import base64
import logging
from dataclasses import dataclass
from uuid import UUID

from backend.app.application.errors import TranscriptNotFoundError, VideoNotFoundError
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.infrastructure.database.repositories import (
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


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


@dataclass(frozen=True, slots=True)
class TtsOutputContent:
    """One TTS output's content, ready for the API envelope (ADR-0015).

    Pairs a ``TtsOutput`` with its parent ``Translation``'s ``segment_id``
    (a ``TtsOutput`` only carries ``translation_id`` — the frontend viewer
    keys by segment, not translation, so the mapping is resolved here
    rather than pushed onto the API layer). Modeled directly on Phase 8's
    ``AssetContent``: id, a small set of scalar fields, and pre-resolved
    ``content_base64``.
    """

    id: UUID
    segment_id: UUID
    duration_ms: int
    content_base64: str


def list_transcript_tts_outputs(transcript_id: UUID) -> list[TtsOutputContent]:
    """Return a transcript's TTS outputs with their raw audio base64-encoded.

    Backs ``GET /transcripts/{id}/tts-outputs`` (ADR-0015). Raises
    :class:`TranscriptNotFoundError` if ``transcript_id`` does not
    reference an existing transcript. A transcript whose job hasn't
    reached ``tts`` yet legitimately has zero outputs — that is a normal
    empty list, not an error.

    ``TtsOutput`` rows are keyed by ``translation_id``, not
    ``transcript_id`` — there is no single repository call for "every TTS
    output of a transcript". Each of the transcript's translations is
    fetched first (``list_for_transcript``, Phase 11), then each
    translation's outputs are listed and flattened together in this small
    loop — a transcript typically has a handful of translations, each
    with at most one or a few outputs, so no new repository method is
    warranted for this aggregation.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcript_exists = repository.get(transcript_id) is not None
        pending: list[tuple[TtsOutput, UUID]] = []
        if transcript_exists:
            translation_repository = SqliteTranslationRepository(session)
            translations = translation_repository.list_for_transcript(transcript_id)
            for translation in translations:
                outputs = translation_repository.list_tts_outputs(translation.id)
                pending.extend((output, translation.segment_id) for output in outputs)
    if not transcript_exists:
        raise TranscriptNotFoundError(transcript_id)

    contents: list[TtsOutputContent] = []
    for output, segment_id in pending:
        try:
            with open(output.audio_path, "rb") as audio_file:
                raw_bytes = audio_file.read()
        except OSError as exc:
            LOGGER.warning(
                "TTS output audio file missing for transcript %s (output %s): %s",
                transcript_id,
                output.id,
                exc,
            )
            continue
        contents.append(
            TtsOutputContent(
                id=output.id,
                segment_id=segment_id,
                duration_ms=output.duration_ms,
                content_base64=base64.b64encode(raw_bytes).decode("ascii"),
            )
        )
    return contents
