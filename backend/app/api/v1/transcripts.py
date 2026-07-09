"""Transcript endpoints (part 20 accepted extension; ADR-0011/ADR-0012).

Most routes are thin wrappers around
``backend.app.application.queries.transcript`` — transcripts, segments,
speakers, and TTS outputs are pipeline-produced and read-only here.
Phase 14 adds one write endpoint, ``PATCH /translations/{id}``, backed
by ``backend.app.application.commands.translation``: the review
workflow's only mutation, letting a user correct a segment's Khmer text
or mark it reviewed after the ``translation`` stage has produced it.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.commands import translation as translation_commands
from backend.app.application.errors import (
    TranscriptNotFoundError,
    TranslationNotFoundError,
    VideoNotFoundError,
)
from backend.app.application.queries import transcript as transcript_queries
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import Translation

router = APIRouter(prefix="/transcripts", tags=["transcripts"])


class TranscriptData(BaseModel):
    """Public representation of a stored transcript.

    ``raw_json`` is deliberately omitted (ADR-0011: "the API returns
    typed fields only" — it stays server-side).
    """

    id: UUID
    video_id: UUID
    provider: str
    language: str
    confidence: float | None


class TranscriptSegmentData(BaseModel):
    """Public representation of one transcript segment."""

    id: UUID
    sequence: int
    start_ms: int
    end_ms: int
    text: str
    speaker_id: UUID | None
    confidence: float | None


class SpeakerData(BaseModel):
    """Public representation of a stored speaker."""

    id: UUID
    label: str
    estimated_gender: str | None
    confidence: float | None


class TtsOutputData(BaseModel):
    """Public representation of a stored TTS output (ADR-0015).

    ``content_base64`` is the raw WAV bytes at the output's storage path,
    base64-encoded — the same uniform delivery mechanism ADR-0010 already
    established for video assets. ``segment_id`` (not ``translation_id``)
    is exposed since the frontend viewer keys by segment.
    """

    id: UUID
    segment_id: UUID
    duration_ms: int
    content_base64: str


class TranslationData(BaseModel):
    """Public representation of a stored translation.

    ``glossary_version`` is included (unlike ``TranscriptData``'s
    omission of ``raw_json``): it costs nothing to expose and, per
    ADR-0013, anticipates the future review workflow the ``reviewed``/
    ``glossary_version`` columns already prepare for.
    """

    id: UUID
    segment_id: UUID
    source_text: str
    translated_text: str
    provider: str
    reviewed: bool
    glossary_version: str | None


class TranslationUpdateRequest(BaseModel):
    """Partial update for a translation (Phase 14 review workflow).

    Editing ``translated_text`` invalidates any existing synthesized
    audio for the segment — ``update_translation`` deletes it in the
    same transaction. The caller re-runs the ``tts`` queue stage to
    synthesize again. Unknown fields are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    translated_text: str | None = Field(default=None, min_length=1)
    reviewed: bool | None = None

    @field_validator("translated_text")
    @classmethod
    def validate_translated_text(cls, value: str | None) -> str | None:
        """Reject blank translations."""
        if value is not None and not value.strip():
            raise ValueError("translated_text must not be blank")
        return value


def _to_data(transcript: Transcript) -> TranscriptData:
    """Map a transcript entity to its API representation."""
    return TranscriptData(
        id=transcript.id,
        video_id=transcript.video_id,
        provider=transcript.provider,
        language=transcript.language,
        confidence=transcript.confidence,
    )


def _segment_to_data(segment: TranscriptSegment) -> TranscriptSegmentData:
    """Map a transcript-segment entity to its API representation."""
    return TranscriptSegmentData(
        id=segment.id,
        sequence=segment.sequence,
        start_ms=segment.start_ms,
        end_ms=segment.end_ms,
        text=segment.text,
        speaker_id=segment.speaker_id,
        confidence=segment.confidence,
    )


def _speaker_to_data(speaker: Speaker) -> SpeakerData:
    """Map a speaker entity to its API representation."""
    return SpeakerData(
        id=speaker.id,
        label=speaker.label,
        estimated_gender=speaker.estimated_gender,
        confidence=speaker.confidence,
    )


def _translation_to_data(translation: Translation) -> TranslationData:
    """Map a translation entity to its API representation."""
    return TranslationData(
        id=translation.id,
        segment_id=translation.segment_id,
        source_text=translation.source_text,
        translated_text=translation.translated_text,
        provider=translation.provider,
        reviewed=translation.reviewed,
        glossary_version=translation.glossary_version,
    )


def _tts_output_to_data(
    output: transcript_queries.TtsOutputContent,
) -> TtsOutputData:
    """Map a TTS output's resolved content to its API representation."""
    return TtsOutputData(
        id=output.id,
        segment_id=output.segment_id,
        duration_ms=output.duration_ms,
        content_base64=output.content_base64,
    )


def _video_not_found() -> HTTPException:
    """Build the structured 404 error for a missing video."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "VIDEO_NOT_FOUND",
            "message": "The requested video does not exist.",
            "recoverable": True,
        },
    )


def _transcript_not_found() -> HTTPException:
    """Build the structured 404 error for a missing transcript."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "TRANSCRIPT_NOT_FOUND",
            "message": "The requested transcript does not exist.",
            "recoverable": True,
        },
    )


def _translation_not_found() -> HTTPException:
    """Build the structured 404 error for a missing translation."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "TRANSLATION_NOT_FOUND",
            "message": "The requested translation does not exist.",
            "recoverable": True,
        },
    )


@router.get(
    "",
    response_model=SuccessResponse[list[TranscriptData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="List a video's transcripts",
)
def list_transcripts(
    video_id: Annotated[UUID, Query()],
) -> SuccessResponse[list[TranscriptData]]:
    """Return a video's transcripts ordered by creation time (ADR-0011).

    Returns an empty list (not an error) when the video exists but has
    no transcripts yet.
    """
    try:
        transcripts = transcript_queries.list_transcripts(video_id)
    except VideoNotFoundError as exc:
        raise _video_not_found() from exc
    return SuccessResponse(data=[_to_data(transcript) for transcript in transcripts])


@router.get(
    "/{transcript_id}",
    response_model=SuccessResponse[TranscriptData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a transcript",
)
def get_transcript(transcript_id: UUID) -> SuccessResponse[TranscriptData]:
    """Return the transcript with the supplied identifier."""
    try:
        transcript = transcript_queries.get_transcript(transcript_id)
    except TranscriptNotFoundError as exc:
        raise _transcript_not_found() from exc
    return SuccessResponse(data=_to_data(transcript))


@router.get(
    "/{transcript_id}/segments",
    response_model=SuccessResponse[list[TranscriptSegmentData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a transcript's segments",
)
def get_transcript_segments(
    transcript_id: UUID,
) -> SuccessResponse[list[TranscriptSegmentData]]:
    """Return a transcript's segments ordered by sequence."""
    try:
        segments = transcript_queries.list_transcript_segments(transcript_id)
    except TranscriptNotFoundError as exc:
        raise _transcript_not_found() from exc
    return SuccessResponse(data=[_segment_to_data(segment) for segment in segments])


@router.get(
    "/{transcript_id}/speakers",
    response_model=SuccessResponse[list[SpeakerData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a transcript's speakers",
)
def get_transcript_speakers(
    transcript_id: UUID,
) -> SuccessResponse[list[SpeakerData]]:
    """Return a transcript's speakers ordered by label (ADR-0012).

    Returns an empty list (not an error) when the transcript exists but
    the ``speaker_detection`` stage hasn't run yet.
    """
    try:
        speakers = transcript_queries.list_transcript_speakers(transcript_id)
    except TranscriptNotFoundError as exc:
        raise _transcript_not_found() from exc
    return SuccessResponse(data=[_speaker_to_data(speaker) for speaker in speakers])


@router.get(
    "/{transcript_id}/translations",
    response_model=SuccessResponse[list[TranslationData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a transcript's translations",
)
def get_transcript_translations(
    transcript_id: UUID,
) -> SuccessResponse[list[TranslationData]]:
    """Return a transcript's translations ordered by creation time (ADR-0013).

    Returns an empty list (not an error) when the transcript exists but
    the ``translation`` stage hasn't run yet.
    """
    try:
        translations = transcript_queries.list_transcript_translations(transcript_id)
    except TranscriptNotFoundError as exc:
        raise _transcript_not_found() from exc
    return SuccessResponse(
        data=[_translation_to_data(translation) for translation in translations]
    )


@router.get(
    "/{transcript_id}/tts-outputs",
    response_model=SuccessResponse[list[TtsOutputData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a transcript's TTS outputs",
)
def get_transcript_tts_outputs(
    transcript_id: UUID,
) -> SuccessResponse[list[TtsOutputData]]:
    """Return a transcript's synthesized audio outputs (ADR-0015).

    Returns an empty list (not an error) when the transcript exists but
    the ``tts`` stage hasn't run yet. Each output's raw WAV bytes are
    delivered base64-encoded, the same convention ADR-0010 established
    for video assets.
    """
    try:
        outputs = transcript_queries.list_transcript_tts_outputs(transcript_id)
    except TranscriptNotFoundError as exc:
        raise _transcript_not_found() from exc
    return SuccessResponse(data=[_tts_output_to_data(output) for output in outputs])


@router.patch(
    "/translations/{translation_id}",
    response_model=SuccessResponse[TranslationData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Update a translation",
)
def update_translation(
    translation_id: UUID, payload: TranslationUpdateRequest
) -> SuccessResponse[TranslationData]:
    """Correct a segment's Khmer translation or mark it reviewed (Phase 14).

    Editing ``translated_text`` deletes the segment's existing TTS
    output, if any — the frontend then shows the segment as "not yet
    synthesized" until the ``tts`` stage re-runs.
    """
    updates = translation_commands.TranslationUpdates(
        translated_text=payload.translated_text,
        reviewed=payload.reviewed,
    )
    try:
        translation = translation_commands.update_translation(translation_id, updates)
    except TranslationNotFoundError as exc:
        raise _translation_not_found() from exc
    return SuccessResponse(data=_translation_to_data(translation))
