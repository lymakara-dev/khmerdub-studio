"""Real ``audio_alignment`` stage worker (Phase 15, ADR-0008's reserved slot).

Reads the video's canonical transcript (Phase 9's "first is canonical"
posture, reused verbatim by every prior real worker), its segments, and
each segment's ``Translation``/``TtsOutput`` pair (Phase 13's synthesized
audio). For each segment independently — no cross-segment timeline
renegotiation — conservatively stretches/compresses that segment's
synthesized WAV toward its own ``start_ms``/``end_ms`` window via
``infrastructure.ffmpeg.audio_alignment.align_audio``, then overwrites
that segment's existing ``TtsOutput`` row in place (mirroring Phase 12's
in-place refinement of ``Translation.translated_text`` — a full pipeline
re-run regenerates everything from scratch anyway, so there is nothing to
preserve separately).

Unlike ``TtsWorker``'s all-or-nothing posture (ADR-0015), alignment
degrades gracefully per segment (Phase 12's refinement posture, a
deliberate divergence recorded in the Phase 15 design spec): a single
segment's alignment failure logs a warning and leaves that segment's
existing ``TtsOutput`` untouched — the raw synthesized audio is already
usable, just imperfectly synced, so failing the whole stage over one
segment would discard otherwise-good work. The stage itself always
completes.

A segment's alignment "ceiling" (the point past which its aligned audio
is flagged, though never truncated) is the next segment's ``start_ms``,
or the video's own ``duration_ms`` for the last segment. A segment with
no ``Translation`` yet, or a ``Translation`` with no ``TtsOutput`` yet, is
skipped, not an error — continues the established "upstream stage hasn't
produced data yet" posture every prior real worker already follows.

DB work is bridged through ``asyncio.to_thread`` like every other real
worker; ``align_audio`` itself is a blocking ffmpeg subprocess call, also
bridged the same way.
"""

import asyncio
import json
import logging
import time
from pathlib import Path
from uuid import UUID

from backend.app.config.settings import get_settings
from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.audio_alignment import (
    AudioAlignmentError,
    align_audio,
)
from backend.app.infrastructure.filesystem.checksum import compute_sha256
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"


def _load_video(job_id: UUID) -> tuple[UUID, int] | None:
    """Return ``(video_id, video_duration_ms)`` for a job's video, if both exist."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            return None
        video = SqliteVideoRepository(session).get(job.video_id)
    return None if video is None else (video.id, video.duration_ms)


def _load_transcript_state(
    video_id: UUID,
) -> tuple[UUID, list[TranscriptSegment]] | None:
    """Return ``(transcript_id, segments)`` for the video's canonical transcript.

    ``None`` when the video has no transcript at all. "Canonical" is the
    first entry from ``list_for_video``, the same one-transcript-per-video
    posture every prior real worker already reuses.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        if not transcripts:
            return None
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    return transcript.id, segments


def _load_translations_by_segment(transcript_id: UUID) -> dict[UUID, Translation]:
    """Return the transcript's translations keyed by their segment id."""
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    return {translation.segment_id: translation for translation in translations}


def _load_tts_output(translation_id: UUID) -> TtsOutput | None:
    """Return a translation's current TtsOutput, if the tts stage produced one.

    A translation has at most one TtsOutput in practice (the tts stage
    replaces rather than appends on re-run) — the first entry is treated
    as canonical, the same posture used throughout this codebase.
    """
    with session_scope() as session:
        outputs = SqliteTranslationRepository(session).list_tts_outputs(
            translation_id
        )
    return outputs[0] if outputs else None


def _alignment_directory(video_id: UUID) -> Path:
    """Return (without creating) the per-video alignment media directory."""
    return get_settings().data_directory / "media" / str(video_id) / "audio_alignment"


def _align_one_segment(
    video_id: UUID,
    segment: TranscriptSegment,
    tts_output: TtsOutput,
    ceiling_ms: int,
) -> bool:
    """Align one segment's TTS audio and persist it in place.

    Returns ``True`` on success, ``False`` on a caught alignment failure
    (graceful degrade: the segment's existing ``TtsOutput`` is left
    untouched).
    """
    alignment_dir = _alignment_directory(video_id)
    alignment_dir.mkdir(parents=True, exist_ok=True)
    output_path = alignment_dir / f"{segment.id}.wav"
    target_duration_ms = segment.end_ms - segment.start_ms

    try:
        aligned = align_audio(
            Path(tts_output.audio_path),
            output_path,
            target_duration_ms,
            ceiling_ms,
        )
    except AudioAlignmentError as exc:
        LOGGER.warning(
            "Audio alignment failed for segment %s, leaving unaligned: %s",
            segment.id,
            exc.reason,
        )
        return False

    if not aligned.within_ceiling:
        LOGGER.warning(
            "Segment %s's aligned audio (%d ms) overflows past its sync "
            "ceiling (%d ms)",
            segment.id,
            aligned.duration_ms,
            ceiling_ms,
        )

    with session_scope() as session:
        SqliteTranslationRepository(session).save_tts_output(
            TtsOutput(
                id=tts_output.id,
                translation_id=tts_output.translation_id,
                audio_path=str(aligned.output_path),
                duration_ms=aligned.duration_ms,
                checksum=compute_sha256(aligned.output_path),
            )
        )
    return True


class AudioAlignmentWorker(StageWorker):
    """Conservatively stretches/pads each segment's TTS audio toward sync."""

    stage = Stage.AUDIO_ALIGNMENT

    async def run(self, context: StageContext) -> StageResult:
        """Align every segment's synthesized audio toward its original timing."""
        start = time.monotonic()
        context.report_progress(0.0)

        loaded_video = await asyncio.to_thread(_load_video, context.job_id)
        if loaded_video is None:
            LOGGER.warning(
                "Audio alignment stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )
        video_id, video_duration_ms = loaded_video

        transcript_state = await asyncio.to_thread(_load_transcript_state, video_id)
        if transcript_state is None:
            LOGGER.info(
                "Audio alignment stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"aligned_count": 0}),
            )
        transcript_id, segments = transcript_state
        if not segments:
            LOGGER.info(
                "Audio alignment stage skipped for job %s: transcript has no "
                "segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"aligned_count": 0}),
            )
        context.report_progress(0.2)

        translations_by_segment = await asyncio.to_thread(
            _load_translations_by_segment, transcript_id
        )

        aligned_count = 0
        for index, segment in enumerate(segments):
            translation = translations_by_segment.get(segment.id)
            if translation is not None:
                tts_output = await asyncio.to_thread(
                    _load_tts_output, translation.id
                )
                if tts_output is not None:
                    ceiling_ms = (
                        segments[index + 1].start_ms
                        if index + 1 < len(segments)
                        else video_duration_ms
                    )
                    succeeded = await asyncio.to_thread(
                        _align_one_segment,
                        video_id,
                        segment,
                        tts_output,
                        ceiling_ms,
                    )
                    if succeeded:
                        aligned_count += 1
            context.report_progress(0.2 + 0.8 * (index + 1) / len(segments))

        context.report_progress(1.0)
        LOGGER.info(
            "Audio alignment stage completed for job %s: %d segments aligned",
            context.job_id,
            aligned_count,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            metadata_json=json.dumps({"aligned_count": aligned_count}),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
