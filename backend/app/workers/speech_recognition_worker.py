"""Real ``speech_recognition`` stage worker (ADR-0011, Phase 9 WP-2).

Transcribes the video's ``audio`` asset (the Phase 8 ``extract_audio``
output — already mono 16 kHz WAV) through the injected ``SpeechProvider``
and persists one ``Transcript`` plus its ordered ``TranscriptSegment``
rows — the first writes to those Phase 4 tables. A video with no
``audio`` asset (silent video) completes the stage normally with no
transcript, consistent with ``extract_audio``'s own skip. A re-run
deletes the video's previous transcripts in the same transaction that
persists the new one, so a stale or partial transcript never survives
beside a retry's output (ADR-0011). DB work is bridged through
``asyncio.to_thread`` like the other real workers; the provider is
already async and bridges its own blocking work.
"""

import asyncio
import json
import logging
import time
from pathlib import Path
from uuid import UUID

from backend.app.domain.entities.transcript import Transcript, TranscriptSegment
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.providers.exceptions import (
    ModelUnavailableError,
    TranscriptionError,
)
from backend.app.providers.speech import SpeechProvider, TranscriptionResult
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


def _find_audio_asset_path(video_id: UUID) -> Path | None:
    """Return the path of the video's ``audio`` asset, if one was persisted."""
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    for asset in assets:
        if asset.asset_type == "audio":
            return Path(asset.file_path)
    return None


def _mean_segment_confidence(result: TranscriptionResult) -> float | None:
    """Mean of the segment confidences, or ``None`` when none reports one."""
    confidences = [
        segment.confidence
        for segment in result.segments
        if segment.confidence is not None
    ]
    if not confidences:
        return None
    return sum(confidences) / len(confidences)


def _replace_transcript(
    video_id: UUID, provider_id: str, result: TranscriptionResult
) -> tuple[UUID, int]:
    """Atomically replace the video's transcripts with the new result.

    Prior-transcript deletion, the new ``Transcript`` insert, and the
    batch segment insert all share one ``session_scope()`` transaction
    (ADR-0011: a re-run must not leave a stale or partial transcript
    beside the new one). Returns ``(transcript_id, segment_count)``.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        for stale in repository.list_for_video(video_id):
            repository.delete(stale.id)
        transcript = repository.save(
            Transcript(
                video_id=video_id,
                provider=provider_id,
                language=result.language,
                raw_json=result.raw_json,
                confidence=_mean_segment_confidence(result),
            )
        )
        repository.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=sequence,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=segment.text,
                    speaker_id=None,
                    confidence=segment.confidence,
                )
                for sequence, segment in enumerate(result.segments)
            ]
        )
    return transcript.id, len(result.segments)


class SpeechRecognitionWorker(StageWorker):
    """Transcribes the extracted audio and persists the transcript."""

    stage = Stage.SPEECH_RECOGNITION

    def __init__(self, provider: SpeechProvider) -> None:
        self._provider = provider

    async def run(self, context: StageContext) -> StageResult:
        """Transcribe the ``audio`` asset and persist transcript rows."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "Speech-recognition stage failed for job %s: "
                "job or video not found",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="job or video record not found",
            )

        audio_path = await asyncio.to_thread(_find_audio_asset_path, video_id)
        if audio_path is None:
            LOGGER.info(
                "Speech-recognition stage skipped for job %s: no audio asset",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        if not audio_path.is_file():
            LOGGER.warning(
                "Speech-recognition stage failed for job %s: "
                "audio asset file missing on disk",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="audio asset file missing on disk",
            )
        context.report_progress(0.1)

        try:
            result = await self._provider.transcribe(audio_path)
        except ModelUnavailableError as exc:
            LOGGER.warning(
                "Speech-recognition stage failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_PROVIDER_UNAVAILABLE,
                error_message=exc.reason,
            )
        except TranscriptionError as exc:
            LOGGER.warning(
                "Speech-recognition stage failed for job %s: %s",
                context.job_id,
                exc.reason,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message=exc.reason,
            )
        context.report_progress(0.9)

        transcript_id, segment_count = await asyncio.to_thread(
            _replace_transcript, video_id, self._provider.id, result
        )
        context.report_progress(1.0)
        LOGGER.info(
            "Speech-recognition stage completed for job %s: "
            "%d segments, language %s",
            context.job_id,
            segment_count,
            result.language,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            provider=self._provider.id,
            metadata_json=json.dumps(
                {
                    "transcript_id": str(transcript_id),
                    "segments": segment_count,
                    "language": result.language,
                }
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
