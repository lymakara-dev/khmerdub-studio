"""Real ``speaker_detection`` stage worker (ADR-0012, Phase 10 WP-2).

Diarizes the video's ``audio`` asset (the Phase 8 output, same file
``SpeechRecognitionWorker`` already transcribed) through the injected
``DiarizationProvider``, assigns each of the transcript's segments to a
speaker by midpoint overlap, estimates each speaker's gender from their
voiced ranges, and persists the result. A video with no transcript
(silent video, Phase 9's own skip), a transcript with zero segments
(empty-speech-result case), or no ``audio`` asset all complete the stage
normally with nothing to do — diarization is a refinement layered on an
already-optional upstream stage, never a hard gate (ADR-0012).

When the provider raises ``DiarizationUnavailableError`` (no Hugging
Face token, license not accepted, pipeline load/inference failure), the
stage does not fail: it falls back to one implicit speaker
(``SPEAKER_00``) spanning the transcript's full segment range
(ADR-0012's graceful fallback).

A re-run must replace the transcript's prior speakers without violating
``transcript_segments.speaker_id``'s ``ON DELETE RESTRICT`` foreign key
onto ``speakers.id``: every affected segment's ``speaker_id`` is nulled
via ``assign_speakers`` *before* the stale ``Speaker`` rows are deleted,
all inside one ``session_scope()`` transaction (ADR-0012, mirroring
ADR-0011's transcript re-run-replaces posture). DB work is bridged
through ``asyncio.to_thread`` like the other real workers; the provider
is already async and bridges its own blocking work.
"""

import asyncio
import json
import logging
import time
from pathlib import Path
from uuid import UUID

from backend.app.domain.entities.transcript import Speaker, TranscriptSegment
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.providers.diarization import DiarizationProvider, DiarizationTurn
from backend.app.providers.exceptions import DiarizationUnavailableError
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_INVALID_MEDIA = "INVALID_MEDIA"
_FALLBACK_LABEL = "SPEAKER_00"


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
    the same one-transcript-per-video posture ADR-0011 established.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        if not transcripts:
            return None
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    return transcript.id, segments


def _find_audio_asset_path(video_id: UUID) -> Path | None:
    """Return the path of the video's ``audio`` asset, if one was persisted."""
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    for asset in assets:
        if asset.asset_type == "audio":
            return Path(asset.file_path)
    return None


def _fallback_turn(segments: list[TranscriptSegment]) -> tuple[DiarizationTurn, ...]:
    """Build the single-speaker fallback turn spanning every segment.

    Computed from the full min/max of every segment's timestamps rather
    than assuming ``segments[0]``/``segments[-1]`` are chronological
    extremes: ``list_segments`` orders by ``sequence``, which in practice
    tracks time, but taking the explicit min/max costs nothing and never
    relies on that assumption holding.
    """
    earliest_start = min(segment.start_ms for segment in segments)
    latest_end = max(segment.end_ms for segment in segments)
    return (
        DiarizationTurn(
            speaker_label=_FALLBACK_LABEL,
            start_ms=earliest_start,
            end_ms=latest_end,
        ),
    )


def _closest_turn_by_start(
    turns: tuple[DiarizationTurn, ...], midpoint: int
) -> DiarizationTurn:
    """Return the turn whose ``start_ms`` is nearest ``midpoint``."""
    return min(turns, key=lambda turn: abs(turn.start_ms - midpoint))


def _assign_segment_to_turn(
    segment: TranscriptSegment, turns: tuple[DiarizationTurn, ...]
) -> DiarizationTurn | None:
    """Return the turn that owns ``segment``, by midpoint overlap.

    A segment is assigned to the turn whose ``[start_ms, end_ms)`` range
    contains its midpoint. When diarization leaves a gap the midpoint
    falls into (a real possibility: pyannote turns rarely tile a
    transcript's segments perfectly), the segment is assigned to the
    turn closest by start-time proximity rather than left unassigned —
    a nearby speaker guess is more useful to the viewer than a blank
    speaker column, and midpoint-adjacent turns are the most plausible
    owner of a small gap (judgment call, ADR-0012 leaves this open;
    reported to the lead). Returns ``None`` only when there are no turns
    at all.
    """
    if not turns:
        return None
    midpoint = (segment.start_ms + segment.end_ms) // 2
    for turn in turns:
        if turn.start_ms <= midpoint < turn.end_ms:
            return turn
    return _closest_turn_by_start(turns, midpoint)


def _assign_segments(
    segments: list[TranscriptSegment], turns: tuple[DiarizationTurn, ...]
) -> dict[UUID, str | None]:
    """Map each segment id to the diarization label it lands on (or ``None``)."""
    assignments: dict[UUID, str | None] = {}
    for segment in segments:
        turn = _assign_segment_to_turn(segment, turns)
        assignments[segment.id] = turn.speaker_label if turn is not None else None
    return assignments


def _group_ranges_by_label(
    turns: tuple[DiarizationTurn, ...],
) -> dict[str, list[tuple[int, int]]]:
    """Collect every turn's ``(start_ms, end_ms)`` range under its label.

    Grouped over ALL of a label's turns (not just the ones a segment
    happened to land on), since ``estimate_gender`` needs the speaker's
    full voiced-range picture to sample pitch from.
    """
    ranges: dict[str, list[tuple[int, int]]] = {}
    for turn in turns:
        ranges.setdefault(turn.speaker_label, []).append((turn.start_ms, turn.end_ms))
    return ranges


async def _estimate_genders(
    provider: DiarizationProvider,
    audio_path: Path,
    ranges_by_label: dict[str, list[tuple[int, int]]],
) -> dict[str, tuple[str | None, float | None]]:
    """Estimate each label's gender, degrading a failure to ``(None, None)``.

    ADR-0012: a gender-estimation failure for one speaker must never fail
    the stage. Catching broadly (not just the provider's own documented
    exceptions) is deliberate here — even an unexpected bug in the pitch
    heuristic should degrade this one speaker's estimate, not crash the
    whole job.
    """
    estimates: dict[str, tuple[str | None, float | None]] = {}
    for label, ranges in ranges_by_label.items():
        try:
            estimate = await provider.estimate_gender(audio_path, tuple(ranges))
        except Exception:  # noqa: BLE001 - per-speaker degrade, ADR-0012
            LOGGER.warning(
                "Gender estimation failed for speaker label %s; "
                "degrading to unestimated",
                label,
            )
            estimates[label] = (None, None)
            continue
        estimates[label] = (estimate.gender.value, estimate.confidence)
    return estimates


def _persist_speaker_assignment(
    transcript_id: UUID,
    segments: list[TranscriptSegment],
    segment_labels: dict[UUID, str | None],
    gender_by_label: dict[str, tuple[str | None, float | None]],
) -> int:
    """Atomically replace the transcript's speakers and segment assignments.

    RESTRICT-safe order (ADR-0012): (1) null every current segment's
    ``speaker_id``, (2) delete the transcript's stale ``Speaker`` rows —
    safe only now that no segment still references them, (3) insert the
    new speakers, (4) reassign segments to the new speaker ids. All four
    steps share one ``session_scope()`` transaction so a re-run never
    leaves a partial state. Returns the persisted speaker count.
    """
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)

        repository.assign_speakers([(segment.id, None) for segment in segments])
        repository.delete_speakers_for_transcript(transcript_id)

        speaker_id_by_label: dict[str, UUID] = {}
        for label in sorted(gender_by_label):
            gender, confidence = gender_by_label[label]
            speaker = repository.save_speaker(
                Speaker(
                    transcript_id=transcript_id,
                    label=label,
                    estimated_gender=gender,
                    confidence=confidence,
                )
            )
            speaker_id_by_label[label] = speaker.id

        repository.assign_speakers(
            [
                (
                    segment.id,
                    (
                        speaker_id_by_label.get(segment_label)
                        if (segment_label := segment_labels[segment.id]) is not None
                        else None
                    ),
                )
                for segment in segments
            ]
        )
    return len(speaker_id_by_label)


class SpeakerDetectionWorker(StageWorker):
    """Diarizes the transcript's audio and assigns segments to speakers."""

    stage = Stage.SPEAKER_DETECTION

    def __init__(self, provider: DiarizationProvider) -> None:
        self._provider = provider

    async def run(self, context: StageContext) -> StageResult:
        """Diarize, assign segments to speakers, estimate gender, persist."""
        start = time.monotonic()
        context.report_progress(0.0)

        video_id = await asyncio.to_thread(_load_video_id, context.job_id)
        if video_id is None:
            LOGGER.warning(
                "Speaker-detection stage failed for job %s: "
                "job or video not found",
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
                "Speaker-detection stage skipped for job %s: no transcript",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        transcript_id, segments = transcript_state

        if not segments:
            LOGGER.info(
                "Speaker-detection stage skipped for job %s: no segments",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )

        audio_path = await asyncio.to_thread(_find_audio_asset_path, video_id)
        if audio_path is None:
            LOGGER.info(
                "Speaker-detection stage skipped for job %s: no audio asset",
                context.job_id,
            )
            context.report_progress(1.0)
            return StageResult(
                outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
            )
        if not audio_path.is_file():
            LOGGER.warning(
                "Speaker-detection stage failed for job %s: "
                "audio asset file missing on disk",
                context.job_id,
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_INVALID_MEDIA,
                error_message="audio asset file missing on disk",
            )
        context.report_progress(0.2)

        fallback_engaged = False
        try:
            turns = await self._provider.detect_speakers(audio_path)
        except DiarizationUnavailableError as exc:
            LOGGER.warning(
                "Speaker-detection stage falling back to a single speaker "
                "for job %s: %s",
                context.job_id,
                exc.reason,
            )
            fallback_engaged = True
            turns = _fallback_turn(segments)
        context.report_progress(0.5)

        segment_labels = _assign_segments(segments, turns)
        ranges_by_label = _group_ranges_by_label(turns)
        gender_by_label = await _estimate_genders(
            self._provider, audio_path, ranges_by_label
        )
        context.report_progress(0.8)

        speaker_count = await asyncio.to_thread(
            _persist_speaker_assignment,
            transcript_id,
            segments,
            segment_labels,
            gender_by_label,
        )
        context.report_progress(1.0)
        LOGGER.info(
            "Speaker-detection stage completed for job %s: "
            "%d speakers, fallback=%s",
            context.job_id,
            speaker_count,
            fallback_engaged,
        )
        return StageResult(
            outcome=StageOutcome.COMPLETED,
            duration_ms=_elapsed_ms(start),
            provider=self._provider.id,
            metadata_json=json.dumps(
                {"speaker_count": speaker_count, "fallback": fallback_engaged}
            ),
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
