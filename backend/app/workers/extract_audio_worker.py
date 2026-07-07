"""Real ``extract_audio`` stage worker (ADR-0010, part 22).

Runs real FFmpeg audio extraction into ``<data_directory>/media/<video_id>/
audio.wav``, persists an ``audio`` asset, then computes and persists a
``waveform`` asset (JSON peaks) from that same extracted WAV in one pass.
A video with no audio track (``Video.audio_codec is None``, already known
from import-time probing) is not a failure: the stage completes normally
with nothing generated. Every ffmpeg subprocess call is bridged through
``asyncio.to_thread`` — the same sync-work-in-async-engine pattern
``enqueue_job`` already uses (no new async subprocess machinery).
"""

import asyncio
import logging
import time
from pathlib import Path
from uuid import UUID

from backend.app.config.settings import get_settings
from backend.app.domain.entities.video import Asset
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.audio_extraction import (
    AudioExtractionError,
    extract_audio,
)
from backend.app.infrastructure.ffmpeg.waveform import (
    WaveformComputationError,
    compute_waveform,
)
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_TIMEOUT = "TIMEOUT"


def _load_job_video(job_id: UUID) -> tuple[UUID, Path, str | None] | None:
    """Return (video_id, source_path, audio_codec) for a job's video."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            return None
        video = SqliteVideoRepository(session).get(job.video_id)
    if video is None:
        return None
    return video.id, Path(video.source_path), video.audio_codec


def _extract_and_persist_audio(
    source_path: Path, audio_path: Path, video_id: UUID
) -> None:
    """Run ffmpeg extraction and persist the resulting ``audio`` asset."""
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    extract_audio(source_path, audio_path)
    with session_scope() as session:
        SqliteVideoRepository(session).save_asset(
            Asset(video_id=video_id, asset_type="audio", file_path=str(audio_path))
        )


def _compute_and_persist_waveform(
    audio_path: Path, waveform_path: Path, video_id: UUID
) -> None:
    """Compute waveform peaks and persist the resulting ``waveform`` asset."""
    compute_waveform(audio_path, waveform_path)
    with session_scope() as session:
        SqliteVideoRepository(session).save_asset(
            Asset(
                video_id=video_id,
                asset_type="waveform",
                file_path=str(waveform_path),
            )
        )


class ExtractAudioWorker(StageWorker):
    """Extracts mono 16 kHz audio and computes its waveform peaks."""

    stage = Stage.EXTRACT_AUDIO

    async def run(self, context: StageContext) -> StageResult:
        """Extract audio + waveform, bridging ffmpeg/DB work through a thread."""
        start = time.monotonic()
        context.report_progress(0.0)

        job_video = await asyncio.to_thread(_load_job_video, context.job_id)
        if job_video is None:
            LOGGER.warning(
                "Extract-audio stage failed for job %s: job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )
        video_id, source_path, audio_codec = job_video

        if audio_codec is None:
            LOGGER.info(
                "Extract-audio stage skipped for job %s: no audio track",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )

        media_dir = get_settings().data_directory / "media" / str(video_id)
        audio_path = media_dir / "audio.wav"
        waveform_path = media_dir / "waveform.json"

        try:
            await asyncio.to_thread(
                _extract_and_persist_audio, source_path, audio_path, video_id
            )
            context.report_progress(0.5)
            await asyncio.to_thread(
                _compute_and_persist_waveform, audio_path, waveform_path, video_id
            )
        except AudioExtractionError as exc:
            error_code = _TIMEOUT if exc.timed_out else _INVALID_MEDIA
            LOGGER.warning(
                "Extract-audio stage failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=error_code,
                error_message=exc.reason,
            )
        except WaveformComputationError as exc:
            LOGGER.warning(
                "Waveform computation failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message=exc.reason,
            )

        context.report_progress(1.0)
        LOGGER.info("Extract-audio stage completed for job %s", context.job_id)
        return StageResult(
            outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
