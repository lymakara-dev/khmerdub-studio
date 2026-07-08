"""Real ``tts`` stage worker (ADR-0015, Phase 13 WP-2).

Reads the video's canonical transcript (Phase 9's "first is canonical"
posture, reused verbatim by every prior real worker), its segments, and
each segment's ``Translation`` (Phase 11/12's final, refined Khmer text —
the input to synthesis is always ``Translation.translated_text``, never
``TranscriptSegment.text``, the English original). A video with no
transcript, a transcript with zero segments, or zero translations
(translation stage hasn't run yet, or found nothing to translate) all
complete the stage normally with nothing to synthesize, continuing the
established skip chain.

Unlike ``SpeakerDetectionWorker``'s diarization-unavailable fallback,
synthesis draws no graceful-degrade line (ADR-0015, matching ADR-0013's
translation posture, not ADR-0012's diarization posture): a
``TtsUnavailableError`` from ``provider.synthesize`` maps to a real,
retryable stage failure (``PROVIDER_UNAVAILABLE``) with nothing persisted
from the run — a dub missing even one segment's audio is not usable.

Ordering: every translation is synthesized first, entirely in memory,
before anything touches disk or the database. Only once every synthesis
in the batch has succeeded does the worker write the WAV files and persist
the ``TtsOutput`` rows (in one ``session_scope()`` transaction, replacing
any prior TTS outputs for the transcript via the narrow
``delete_tts_outputs_for_transcript`` — the ``Translation`` rows
themselves are never touched by a TTS re-run). This order matters because
a database rollback cannot un-write a file: if synthesis is interleaved
with persistence and fails partway through, a failed transaction would
still leave orphaned WAV files behind. Synthesizing everything up front
means a mid-batch provider failure leaves no filesystem or database trace
at all.

A filesystem error while writing the WAV batch (distinct from a
``TtsUnavailableError``, which the provider itself raises) is treated as
a ``PROVIDER_UNAVAILABLE`` failure too: there is no perfect existing error
category for "disk write failed mid-stage" (``INVALID_MEDIA`` doesn't fit
since the source media is fine), and ``PROVIDER_UNAVAILABLE`` is already
the retryable code this stage uses for every other failure mode, so
reusing it keeps the retry story uniform. Any WAV files already written
during that failed batch are best-effort removed before returning, so a
retry does not find stale half-written files sitting next to fresh ones.

DB work is bridged through ``asyncio.to_thread`` like every other real
worker; ``provider.synthesize`` is already async and bridges its own
blocking inference.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from backend.app.config.settings import get_settings
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.wav_writer import write_wav
from backend.app.infrastructure.filesystem.checksum import compute_sha256
from backend.app.providers.exceptions import TtsUnavailableError
from backend.app.providers.tts import SynthesizedAudio, TTSProvider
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


def _load_transcript_id(video_id: UUID) -> UUID | None:
    """Return the id of the video's canonical transcript, if one exists.

    "Canonical" is the first entry from ``list_for_video``, the same
    one-transcript-per-video posture ADR-0011 established and every
    later real worker has reused.
    """
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    return transcripts[0].id if transcripts else None


def _segment_count(transcript_id: UUID) -> int:
    """Return how many segments the transcript has."""
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    return len(segments)


def _load_translations(transcript_id: UUID) -> list[Translation]:
    """Return the transcript's translations (Phase 11/12's final Khmer text)."""
    with session_scope() as session:
        return SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )


@dataclass(frozen=True, slots=True)
class _SynthesizedSegment:
    """One translation's synthesis result, ready to be written and persisted."""

    translation_id: UUID
    segment_id: UUID
    audio: SynthesizedAudio


def _tts_directory(video_id: UUID) -> Path:
    """Return (without creating) the per-video TTS media directory (ADR-0010)."""
    return get_settings().data_directory / "media" / str(video_id) / "tts"


def _write_and_persist(
    transcript_id: UUID,
    video_id: UUID,
    synthesized: list[_SynthesizedSegment],
) -> int:
    """Write every WAV file and persist the transcript's new TTS outputs.

    Runs after every synthesis in the batch has already succeeded
    (ADR-0015): writes each WAV to
    ``<data_directory>/media/<video_id>/tts/<segment_id>.wav``, computes
    its checksum, then replaces the transcript's prior ``TtsOutput`` rows
    with the new set in one transaction. If a write fails partway
    through, every WAV already written by this call is best-effort
    removed before the exception propagates, so a retry does not find
    stale files beside the next attempt's fresh ones.
    """
    tts_dir = _tts_directory(video_id)
    tts_dir.mkdir(parents=True, exist_ok=True)

    written_paths: list[Path] = []
    outputs: list[TtsOutput] = []
    try:
        for item in synthesized:
            audio_path = tts_dir / f"{item.segment_id}.wav"
            write_wav(item.audio.samples, item.audio.sample_rate, audio_path)
            written_paths.append(audio_path)
            duration_ms = round(
                len(item.audio.samples) / item.audio.sample_rate * 1000
            )
            outputs.append(
                TtsOutput(
                    translation_id=item.translation_id,
                    audio_path=str(audio_path),
                    duration_ms=duration_ms,
                    checksum=compute_sha256(audio_path),
                )
            )
    except OSError:
        for path in written_paths:
            path.unlink(missing_ok=True)
        raise

    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        repository.delete_tts_outputs_for_transcript(transcript_id)
        for output in outputs:
            repository.save_tts_output(output)
    return len(outputs)


class TtsWorker(StageWorker):
    """Synthesizes Khmer speech for each of a transcript's translations."""

    stage = Stage.TTS

    def __init__(self, provider: TTSProvider) -> None:
        self._provider = provider

    async def run(self, context: StageContext) -> StageResult:
        """Synthesize the canonical transcript's translations and persist them."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "TTS stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )

        transcript_id = await asyncio.to_thread(_load_transcript_id, video_id)
        if transcript_id is None:
            LOGGER.info(
                "TTS stage skipped for job %s: no transcript", context.job_id
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )

        segment_count = await asyncio.to_thread(_segment_count, transcript_id)
        if segment_count == 0:
            LOGGER.info(
                "TTS stage skipped for job %s: transcript has no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )

        translations = await asyncio.to_thread(_load_translations, transcript_id)
        if not translations:
            LOGGER.info(
                "TTS stage skipped for job %s: no translations to synthesize",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        context.report_progress(0.2)

        synthesized: list[_SynthesizedSegment] = []
        try:
            for translation in translations:
                audio = await self._provider.synthesize(translation.translated_text)
                synthesized.append(
                    _SynthesizedSegment(
                        translation_id=translation.id,
                        segment_id=translation.segment_id,
                        audio=audio,
                    )
                )
        except TtsUnavailableError as exc:
            LOGGER.warning(
                "TTS stage failed for job %s: %s", context.job_id, exc.reason
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_PROVIDER_UNAVAILABLE,
                error_message=exc.reason,
            )
        context.report_progress(0.7)

        try:
            synthesized_count = await asyncio.to_thread(
                _write_and_persist, transcript_id, video_id, synthesized
            )
        except OSError as exc:
            LOGGER.warning(
                "TTS stage failed for job %s: WAV write failed: %s",
                context.job_id,
                exc,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_PROVIDER_UNAVAILABLE,
                error_message="failed to write synthesized audio to disk",
            )

        context.report_progress(1.0)
        LOGGER.info(
            "TTS stage completed for job %s: %d segments synthesized",
            context.job_id,
            synthesized_count,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            provider=self._provider.id,
            metadata_json=json.dumps({"synthesized_count": synthesized_count}),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
