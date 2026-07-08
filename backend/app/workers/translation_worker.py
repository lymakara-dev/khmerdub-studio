"""Real ``translation`` stage worker (ADR-0013, ADR-0014, Phase 11 WP-2 /
Phase 12 WP-2).

Batch-translates the video's canonical transcript (Phase 9's "first is
canonical" posture, reused verbatim by ``SpeakerDetectionWorker``) into
Khmer through the injected ``TranslationProvider``, then runs a second,
in-stage refinement pass (ADR-0014: grammar correction, consistent
terminology, more natural phrasing, brand-name preservation) over the
translated text before persisting one ``Translation`` row per segment —
the first writes to the Phase 4 ``translations`` table. A video with no
transcript (silent video, Phase 9's own skip) or a transcript with zero
segments (VAD found no speech) both complete the stage normally with
nothing to translate, continuing the established skip chain.

Unlike ``SpeakerDetectionWorker``'s diarization-unavailable fallback,
translation itself draws no graceful-degrade line (ADR-0013): a
``TranslationUnavailableError`` from ``translate_batch`` maps to a real,
retryable stage failure (``PROVIDER_UNAVAILABLE``) with nothing
persisted from the run — an untranslated job cannot usefully proceed, so
the existing retry mechanism, not a same-run degrade, is how the user
recovers. Refinement never runs at all when translation itself fails.

Refinement, by contrast, degrades gracefully (ADR-0014, a deliberate
divergence from ADR-0013's own posture): when ``refine_batch`` raises
``TranslationUnavailableError``, the stage logs a warning and persists
the unrefined machine translation instead, still completing normally —
a refinement failure still leaves a usable translation on the table,
unlike a translation failure which leaves nothing. Only the final
(refined, or unrefined on degrade) text is ever persisted as
``Translation.translated_text``; the pre-refinement text is not
separately stored anywhere (ADR-0014).

A re-run deletes the transcript's existing ``Translation`` rows before
inserting the new set, in the same transaction — a simple
delete-then-insert, not the RESTRICT-ordering dance ADR-0012 needed for
speakers (nothing yet references ``translations.id`` except
``tts_outputs``, which has no writer until Phase 13). DB work is bridged
through ``asyncio.to_thread`` like the other real workers; the
provider's ``translate_batch``/``refine_batch`` are already async and
bridge their own I/O.
"""

import asyncio
import json
import logging
import time
from uuid import UUID

from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.entities.translation import Translation
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.providers.exceptions import TranslationUnavailableError
from backend.app.providers.translation import TranslationProvider
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"


def _load_video_id(job_id: UUID) -> UUID | None:
    """Return the id of a job's video, if both records exist."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            return None
        video = SqliteVideoRepository(session).get(job.video_id)
    return None if video is None else video.id


def _load_transcript_state(
    video_id: UUID,
) -> tuple[UUID, list[TranscriptSegment]] | None:
    """Return ``(transcript_id, segments)`` for the video's canonical transcript.

    ``None`` when the video has no transcript at all (silent video, the
    Phase 9 skip). "Canonical" is the first entry from ``list_for_video``,
    the same one-transcript-per-video posture ADR-0011 established and
    ADR-0012 already reused.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        if not transcripts:
            return None
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    return transcript.id, segments


def _replace_translations(
    transcript_id: UUID,
    segments: list[TranscriptSegment],
    translated_texts: tuple[str, ...],
    provider_id: str,
) -> int:
    """Atomically replace the transcript's translations with the new set.

    Prior-translation deletion and every new ``Translation`` insert share
    one ``session_scope()`` transaction (ADR-0013: a re-run must not leave
    a stale or partial translation set beside the new one). Returns the
    persisted translation count.
    """
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        repository.delete_for_transcript(transcript_id)
        for segment, translated_text in zip(segments, translated_texts, strict=True):
            repository.save(
                Translation(
                    transcript_id=transcript_id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text=translated_text,
                    provider=provider_id,
                    reviewed=False,
                )
            )
    return len(segments)


class TranslationWorker(StageWorker):
    """Batch-translates a transcript's segments into Khmer and persists them."""

    stage = Stage.TRANSLATION

    def __init__(self, provider: TranslationProvider) -> None:
        self._provider = provider

    async def run(self, context: StageContext) -> StageResult:
        """Translate the canonical transcript's segments and persist them."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "Translation stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )

        transcript_state = await asyncio.to_thread(_load_transcript_state, video_id)
        if transcript_state is None:
            LOGGER.info(
                "Translation stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        transcript_id, segments = transcript_state

        if not segments:
            LOGGER.info(
                "Translation stage skipped for job %s: no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        context.report_progress(0.2)

        texts = tuple(segment.text for segment in segments)
        try:
            translated_texts = await self._provider.translate_batch(texts)
        except TranslationUnavailableError as exc:
            LOGGER.warning(
                "Translation stage failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_PROVIDER_UNAVAILABLE,
                error_message=exc.reason,
            )
        context.report_progress(0.7)

        refined = True
        try:
            final_texts = await self._provider.refine_batch(translated_texts)
        except TranslationUnavailableError as exc:
            LOGGER.warning(
                "Translation stage refinement pass failed for job %s, "
                "falling back to the unrefined translation: %s",
                context.job_id,
                exc.reason,
            )
            refined = False
            final_texts = translated_texts
        context.report_progress(0.9)

        translated_count = await asyncio.to_thread(
            _replace_translations,
            transcript_id,
            segments,
            final_texts,
            self._provider.id,
        )
        context.report_progress(1.0)
        LOGGER.info(
            "Translation stage completed for job %s: %d segments translated, "
            "refined=%s",
            context.job_id,
            translated_count,
            refined,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            provider=self._provider.id,
            metadata_json=json.dumps(
                {"translated_count": translated_count, "refined": refined}
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
