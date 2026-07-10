"""Real ``rendering`` stage worker (ADR-0016, Phase 16 WP-2).

Assembles the Khmer dub track from each segment's *current* ``TtsOutput``
audio (Phase 13's synthesis, refined in place by Phase 15's alignment),
mixes it over a silent base lasting the video's ``duration_ms``
(``infrastructure.ffmpeg.dub_mix``), re-encodes the source video with
that track as AAC into ``media/<video_id>/rendering/<job_id>.mp4``
(``infrastructure.ffmpeg.render``), validates the output against the
rendering spec's checklist, and persists exactly one ``RenderJob`` row —
replacing the job's previous render rows via the narrow
``delete_render_jobs_for_job`` (the same replacement posture as Phase
13's TTS outputs).

Skip chain (the established "upstream stage hasn't produced data yet"
posture): no transcript, zero segments, or zero segments with a
``TtsOutput`` all complete the stage as a logged no-op. A segment
*without* a ``TtsOutput`` while others have one is logged as a warning
and omitted from the mix — tolerating upstream graceful degrade
(ADR-0016), not a failure.

Failure posture is ALL-OR-NOTHING (ADR-0013/0015's posture, not
ADR-0012's): any mix, encode, or validation failure reports
``RENDER_FAILED`` (non-retryable, ADR-0016) with nothing persisted — a
failed render leaves no usable artifact, so there is nothing worth a
row. A missing source video file reports the existing
``SOURCE_FILE_MISSING``. The one internal recovery is the NVENC
fallback: if the ``h264_nvenc`` encode itself raises, the encode is
retried once with ``libx264`` before failing (ADR-0016: "a transient
GPU problem degrades to a slower CPU encode rather than a failed
stage"; this also absorbs NVENC's minimum-frame-size rejection for very
small sources).

Temporary files (the mixed dub WAV and its filter script) are removed
on success and preserved on failure for diagnostics (ADR-0016 / the
rendering spec's cleanup policy). After its success persistence the
worker additionally invokes ``cleanup_derived_media`` (ADR-0017, Phase
17): a best-effort, keep-set-guarded sweep of the video's superseded
``tts/`` WAVs, stray ``.stretched.wav`` files, and prior-run rendering
diagnostics — never on failure or skip paths, and never a stage
failure. ``report_progress`` emits coarse milestones (mix complete,
encode complete, validated) — parsing ffmpeg's ``-progress`` stream is
deferred (ADR-0016).

DB work and the blocking ffmpeg subprocess calls are bridged through
``asyncio.to_thread`` like every other real worker.
"""

import asyncio
import json
import logging
import time
from functools import partial
from pathlib import Path
from uuid import UUID

from backend.app.application.commands.media import cleanup_derived_media
from backend.app.config.settings import get_settings
from backend.app.domain.entities.job import RenderJob
from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.dub_mix import (
    DubMixError,
    DubSegment,
    mix_dub_track,
)
from backend.app.infrastructure.ffmpeg.encoder_detection import (
    FALLBACK_VIDEO_ENCODER,
    detect_video_encoder,
)
from backend.app.infrastructure.ffmpeg.render import (
    VideoRenderError,
    render_video,
    validate_render,
)
from backend.app.infrastructure.ffmpeg.render_presets import DEFAULT_RENDER_PRESET
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_SOURCE_FILE_MISSING = "SOURCE_FILE_MISSING"
_RENDER_FAILED = "RENDER_FAILED"


def _load_video(job_id: UUID) -> tuple[UUID, Path, int] | None:
    """Return ``(video_id, source_path, duration_ms)`` for a job's video."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            return None
        video = SqliteVideoRepository(session).get(job.video_id)
    if video is None:
        return None
    return video.id, Path(video.source_path), video.duration_ms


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


def _collect_dub_segments(
    transcript_id: UUID, segments: list[TranscriptSegment]
) -> tuple[list[DubSegment], list[UUID]]:
    """Split segments into mixable ``DubSegment``s and TtsOutput-less ids.

    A segment is mixable when it has a ``Translation`` whose first
    ``TtsOutput`` row exists (the "first is canonical" posture — the tts
    stage replaces rather than appends, and the alignment stage refines
    that same row in place). Everything else lands in the second list so
    the caller can log each omission (ADR-0016: omitted with a warning,
    not a failure).
    """
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        translations_by_segment = {
            translation.segment_id: translation
            for translation in repository.list_for_transcript(transcript_id)
        }
        dub_segments: list[DubSegment] = []
        missing_segment_ids: list[UUID] = []
        for segment in segments:
            translation = translations_by_segment.get(segment.id)
            outputs = (
                repository.list_tts_outputs(translation.id)
                if translation is not None
                else []
            )
            if outputs:
                dub_segments.append(
                    DubSegment(
                        wav_path=Path(outputs[0].audio_path),
                        start_ms=segment.start_ms,
                    )
                )
            else:
                missing_segment_ids.append(segment.id)
    return dub_segments, missing_segment_ids


def _rendering_directory(video_id: UUID) -> Path:
    """Return (without creating) the per-video rendering media directory."""
    return get_settings().data_directory / "media" / str(video_id) / "rendering"


def _encode_with_fallback(
    source_path: Path,
    dub_audio_path: Path,
    output_path: Path,
    encoder: str,
    source_duration_ms: int,
) -> str:
    """Encode the MP4, retrying once on ``libx264`` if ``encoder`` fails.

    Returns the encoder ACTUALLY used (ADR-0016: the persisted row must
    record the fallback when it engaged). A failure on the fallback
    encoder itself — or on ``libx264`` when it was the detected encoder
    to begin with — propagates as :class:`VideoRenderError` for the
    caller to report as ``RENDER_FAILED``.
    """
    try:
        render_video(
            source_path,
            dub_audio_path,
            output_path,
            encoder=encoder,
            source_duration_ms=source_duration_ms,
            preset=DEFAULT_RENDER_PRESET,
        )
    except VideoRenderError as exc:
        if encoder == FALLBACK_VIDEO_ENCODER:
            raise
        LOGGER.warning(
            "%s encode failed (%s); retrying once with %s (ADR-0016 fallback)",
            encoder,
            exc.reason,
            FALLBACK_VIDEO_ENCODER,
        )
        render_video(
            source_path,
            dub_audio_path,
            output_path,
            encoder=FALLBACK_VIDEO_ENCODER,
            source_duration_ms=source_duration_ms,
            preset=DEFAULT_RENDER_PRESET,
        )
        return FALLBACK_VIDEO_ENCODER
    return encoder


def _persist_render_job(
    job_id: UUID,
    encoder: str,
    output_path: Path,
    render_duration_ms: int,
) -> None:
    """Replace the job's render rows with one completed ``RenderJob`` row.

    Delete-then-insert in ONE transaction (the tts worker's
    ``session_scope`` posture): a re-run leaves exactly one canonical
    row per job, never a stale one pointing at the overwritten file.
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        repository.delete_render_jobs_for_job(job_id)
        repository.save_render_job(
            RenderJob(
                job_id=job_id,
                encoder=encoder,
                preset=DEFAULT_RENDER_PRESET,
                output_path=str(output_path),
                completed=True,
                render_duration_ms=render_duration_ms,
            )
        )


class RenderingWorker(StageWorker):
    """Mixes the Khmer dub track and encodes the final dubbed MP4."""

    stage = Stage.RENDERING

    async def run(self, context: StageContext) -> StageResult:
        """Mix, encode, validate, and persist the job's dubbed MP4."""
        start = time.monotonic()
        context.report_progress(0.0)

        loaded_video = await asyncio.to_thread(_load_video, context.job_id)
        if loaded_video is None:
            LOGGER.warning(
                "Rendering stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )
        video_id, source_path, video_duration_ms = loaded_video

        transcript_state = await asyncio.to_thread(_load_transcript_state, video_id)
        if transcript_state is None:
            LOGGER.info(
                "Rendering stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"mixed_segment_count": 0}),
            )
        transcript_id, segments = transcript_state
        if not segments:
            LOGGER.info(
                "Rendering stage skipped for job %s: transcript has no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"mixed_segment_count": 0}),
            )

        dub_segments, missing_segment_ids = await asyncio.to_thread(
            _collect_dub_segments, transcript_id, segments
        )
        if not dub_segments:
            LOGGER.info(
                "Rendering stage skipped for job %s: no segment has synthesized "
                "audio yet",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"mixed_segment_count": 0}),
            )
        for segment_id in missing_segment_ids:
            LOGGER.warning(
                "Rendering stage omitting segment %s for job %s: no synthesized "
                "audio (TtsOutput) available",
                segment_id,
                context.job_id,
            )
        context.report_progress(0.1)

        if not source_path.is_file():
            LOGGER.warning(
                "Rendering stage failed for job %s: source video file missing",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_SOURCE_FILE_MISSING,
                error_message="source video file is missing",
            )

        rendering_dir = _rendering_directory(video_id)
        await asyncio.to_thread(
            rendering_dir.mkdir, parents=True, exist_ok=True
        )
        dub_path = rendering_dir / f"{context.job_id}.dub.wav"
        output_path = rendering_dir / f"{context.job_id}.mp4"

        # Mix: intermediates (the dub WAV, its filter script) are
        # preserved on failure for diagnostics (rendering spec cleanup
        # policy; the mix wrapper itself preserves the script file).
        try:
            await asyncio.to_thread(
                mix_dub_track, dub_segments, dub_path, video_duration_ms
            )
        except DubMixError as exc:
            LOGGER.warning(
                "Rendering stage failed for job %s: dub mix failed: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_RENDER_FAILED,
                error_message=exc.reason,
            )
        context.report_progress(0.4)  # milestone: mix complete

        encoder = await asyncio.to_thread(detect_video_encoder)
        encode_start = time.monotonic()
        try:
            used_encoder = await asyncio.to_thread(
                _encode_with_fallback,
                source_path,
                dub_path,
                output_path,
                encoder,
                video_duration_ms,
            )
        except VideoRenderError as exc:
            LOGGER.warning(
                "Rendering stage failed for job %s: encode failed: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_RENDER_FAILED,
                error_message=exc.reason,
            )
        render_duration_ms = _elapsed_ms(encode_start)
        context.report_progress(0.8)  # milestone: encode complete

        validation = await asyncio.to_thread(
            validate_render, output_path, video_duration_ms
        )
        if not validation.valid:
            LOGGER.warning(
                "Rendering stage failed for job %s: output validation failed: %s",
                context.job_id,
                validation.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_RENDER_FAILED,
                error_message=validation.reason,
            )
        context.report_progress(0.9)  # milestone: validated

        await asyncio.to_thread(
            _persist_render_job,
            context.job_id,
            used_encoder,
            output_path,
            render_duration_ms,
        )
        # Success: remove the intermediate dub WAV (its filter script was
        # already removed by the successful mix).
        await asyncio.to_thread(partial(dub_path.unlink, missing_ok=True))
        # Derived-media sweep (ADR-0017): superseded tts/ WAVs, stray
        # .stretched.wav files, prior-run rendering diagnostics. Success
        # path only — never on failure or skip paths. The helper is
        # best-effort and never raises; this guard keeps even an
        # unexpected error from ever failing the stage.
        try:
            await asyncio.to_thread(cleanup_derived_media, video_id)
        except Exception:  # noqa: BLE001 - cleanup must never fail the stage
            LOGGER.exception(
                "Derived-media cleanup unexpectedly raised for video %s; "
                "rendering stage result unaffected",
                video_id,
            )

        context.report_progress(1.0)
        LOGGER.info(
            "Rendering stage completed for job %s: %d segment(s) mixed, "
            "encoder=%s, %d ms encode",
            context.job_id,
            len(dub_segments),
            used_encoder,
            render_duration_ms,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            metadata_json=json.dumps(
                {
                    "mixed_segment_count": len(dub_segments),
                    "omitted_segment_count": len(missing_segment_ids),
                    "encoder": used_encoder,
                }
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
