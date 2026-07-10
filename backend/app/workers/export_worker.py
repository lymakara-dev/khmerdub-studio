"""Real ``export`` stage worker (Phase 18 WP-1, ADR-0018).

The LAST of ADR-0008's nine stages to gain a real worker — with this one
registered, the pipeline has no no-op placeholders left. The stage
materializes the small, deterministic per-job artifacts: SRT and VTT
subtitle files in all three content modes (original / khmer / bilingual
— six small text files) built by ``infrastructure.subtitles``' pure text
builders from the video's canonical transcript segments and their
current translations, written UTF-8 without a BOM (Khmer player
compatibility, ADR-0018 Risks) under ``media/<video_id>/export/`` as
``<mode>.<srt|vtt>``. Heavy containers (MOV/MKV/WAV/MP3) are NOT
pre-produced here — they are WP-2's on-demand user export (ADR-0017's
cleanup discipline).

Each file persists as an ``Asset`` row (``asset_type='subtitle'``, the
first writer of that type) with REPLACEMENT posture (ADR-0016's
pattern): the video's prior subtitle Asset rows are deleted (their files
removed best-effort) and the new set inserted in ONE transaction — one
canonical set per video, a re-run never leaves stale rows.

Skip chain (the established "upstream stage hasn't produced data yet"
posture): no transcript or zero segments completes the stage as a logged
no-op. A segment without a translation degrades gracefully: its cue uses
the original text in the khmer/bilingual modes with ONE logged warning
per affected mode run — subtitles remain useful (ADR-0018).

Validation before completion re-reads every file from disk: non-empty,
cue count == segment count, monotonically non-decreasing cue start
times. Any generation, write, or validation failure reports
``EXPORT_FAILED`` (non-retryable — deterministic text generation,
ADR-0018) with NOTHING persisted (all-or-nothing for the Asset rows,
ADR-0013/0015's posture); like the rendering stage, files already
written before the failure stay on disk for diagnostics. A missing job
or video record reports the existing ``INVALID_MEDIA``.

DB work and file I/O are bridged through ``asyncio.to_thread`` like
every other real worker.
"""

import asyncio
import contextlib
import json
import logging
import time
from pathlib import Path
from uuid import UUID

from backend.app.config.settings import get_settings
from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.entities.video import Asset
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.subtitles import (
    SubtitleFormat,
    SubtitleMode,
    build_cues,
    build_srt,
    build_vtt,
    parse_cue_start_times_ms,
)
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_EXPORT_FAILED = "EXPORT_FAILED"

_SUBTITLE_ASSET_TYPE = "subtitle"


def _load_video_id(job_id: UUID) -> UUID | None:
    """Return the job's video id, if both records exist."""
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


def _load_translated_text_by_segment(transcript_id: UUID) -> dict[UUID, str]:
    """Return the transcript's translated texts keyed by segment id."""
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    return {
        translation.segment_id: translation.translated_text
        for translation in translations
    }


def _export_directory(video_id: UUID) -> Path:
    """Return (without creating) the per-video export media directory."""
    return get_settings().data_directory / "media" / str(video_id) / "export"


def _write_subtitle_files(
    export_dir: Path,
    segments: list[TranscriptSegment],
    translated_text_by_segment: dict[UUID, str],
    job_id: UUID,
) -> tuple[list[tuple[Path, SubtitleFormat]], int]:
    """Generate and write all six subtitle files (blocking; run in a thread).

    Returns ``(written files, untranslated segment count)``. Logs ONE
    graceful-degrade warning per affected mode run (ADR-0018) — the
    khmer/bilingual runs when any segment lacks a translation, never the
    original run.
    """
    export_dir.mkdir(parents=True, exist_ok=True)
    builders = {SubtitleFormat.SRT: build_srt, SubtitleFormat.VTT: build_vtt}
    written: list[tuple[Path, SubtitleFormat]] = []
    untranslated_count = 0
    for mode in SubtitleMode:
        cues, untranslated_segment_ids = build_cues(
            segments, translated_text_by_segment, mode
        )
        if untranslated_segment_ids:
            untranslated_count = len(untranslated_segment_ids)
            LOGGER.warning(
                "Export stage using original text for %d of %d segment(s) "
                "with no translation in %s mode (job %s)",
                len(untranslated_segment_ids),
                len(segments),
                mode.value,
                job_id,
            )
        for subtitle_format, builder in builders.items():
            path = export_dir / f"{mode.value}.{subtitle_format.value}"
            path.write_text(builder(cues), encoding="utf-8", newline="\n")
            written.append((path, subtitle_format))
    return written, untranslated_count


def _validate_subtitle_files(
    files: list[tuple[Path, SubtitleFormat]], segment_count: int
) -> str | None:
    """Re-read every written file and check it; a reason string on failure.

    The DoD checks, against what actually landed on disk: non-empty
    content, cue count == segment count, monotonically non-decreasing cue
    start times.
    """
    for path, subtitle_format in files:
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            return f"{path.name} is empty"
        start_times = parse_cue_start_times_ms(content, subtitle_format)
        if len(start_times) != segment_count:
            return (
                f"{path.name} has {len(start_times)} cue(s), "
                f"expected {segment_count}"
            )
        if any(
            later < earlier
            for earlier, later in zip(start_times, start_times[1:], strict=False)
        ):
            return f"{path.name} has non-monotonic cue start times"
    return None


def _persist_subtitle_assets(video_id: UUID, paths: list[Path]) -> None:
    """Replace the video's subtitle Asset rows with the new set.

    Delete-then-insert in ONE transaction (the tts/rendering workers'
    ``session_scope`` posture): a re-run leaves exactly one canonical set
    per video. Prior rows' files are removed afterwards best-effort
    (never a stage failure), skipping any path the new set reuses.
    """
    new_paths = {str(path) for path in paths}
    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        prior_file_paths = [
            asset.file_path
            for asset in repository.list_assets(video_id)
            if asset.asset_type == _SUBTITLE_ASSET_TYPE
        ]
        repository.delete_subtitle_assets_for_video(video_id)
        for path in paths:
            repository.save_asset(
                Asset(
                    video_id=video_id,
                    asset_type=_SUBTITLE_ASSET_TYPE,
                    file_path=str(path),
                )
            )
    for file_path in prior_file_paths:
        if file_path in new_paths:
            continue
        with contextlib.suppress(OSError):
            Path(file_path).unlink(missing_ok=True)


class ExportWorker(StageWorker):
    """Generates the six SRT/VTT subtitle files and their Asset rows."""

    stage = Stage.EXPORT

    async def run(self, context: StageContext) -> StageResult:
        """Generate, validate, and persist the job's subtitle file set."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "Export stage failed for job %s: job or video not found",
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
                "Export stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"subtitle_file_count": 0}),
            )
        transcript_id, segments = transcript_state
        if not segments:
            LOGGER.info(
                "Export stage skipped for job %s: transcript has no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED,
                duration_ms=_elapsed_ms(start),
                metadata_json=json.dumps({"subtitle_file_count": 0}),
            )
        context.report_progress(0.1)

        translated_text_by_segment = await asyncio.to_thread(
            _load_translated_text_by_segment, transcript_id
        )

        try:
            files, untranslated_count = await asyncio.to_thread(
                _write_subtitle_files,
                _export_directory(video_id),
                segments,
                translated_text_by_segment,
                context.job_id,
            )
            context.report_progress(0.6)  # milestone: files written

            failure_reason = await asyncio.to_thread(
                _validate_subtitle_files, files, len(segments)
            )
        except OSError as exc:
            LOGGER.warning(
                "Export stage failed for job %s: subtitle file I/O failed: %s",
                context.job_id,
                exc,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_EXPORT_FAILED,
                error_message=f"subtitle file I/O failed: {exc}",
            )
        if failure_reason is not None:
            LOGGER.warning(
                "Export stage failed for job %s: subtitle validation failed: %s",
                context.job_id,
                failure_reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_EXPORT_FAILED,
                error_message=failure_reason,
            )
        context.report_progress(0.8)  # milestone: validated

        await asyncio.to_thread(
            _persist_subtitle_assets, video_id, [path for path, _format in files]
        )

        context.report_progress(1.0)
        LOGGER.info(
            "Export stage completed for job %s: %d subtitle file(s), "
            "%d cue(s) each, %d untranslated segment(s) degraded",
            context.job_id,
            len(files),
            len(segments),
            untranslated_count,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            metadata_json=json.dumps(
                {
                    "subtitle_file_count": len(files),
                    "cue_count": len(segments),
                    "untranslated_segment_count": untranslated_count,
                }
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
