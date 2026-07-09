# Audio Synchronization (Phase 15) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the `Stage.AUDIO_ALIGNMENT` no-op placeholder with a real worker that conservatively stretches/compresses each segment's synthesized Khmer audio toward its original segment duration, per `docs/superpowers/specs/2026-07-09-audio-synchronization-design.md`.

**Architecture:** A new pure ffmpeg wrapper (`infrastructure/ffmpeg/audio_alignment.py`) does the actual DSP — read a WAV's duration, compute a bounded `atempo` speed ratio, stretch/compress via ffmpeg, pad with trailing silence if still short, never truncate if still long. A new `AudioAlignmentWorker` calls it once per segment, refining that segment's existing `TtsOutput` row in place (same pattern Phase 12 used for `Translation.translated_text`), gracefully degrading (leaving the row untouched) on a per-segment failure rather than failing the whole stage.

**Tech Stack:** Python, ffmpeg subprocess (`atempo` filter), SQLAlchemy (existing `TranslationRepository`), pytest.

## Global Constraints

- Backend quality gate before any commit: `uv run --extra dev python -m ruff check .` && `python -m mypy backend` && `python -m pytest -q`.
- No new schema, no new `Settings`, no new API endpoint, no new IPC channel — this is a backend-only pipeline stage. `GET /transcripts/{id}/tts-outputs` and the Phase 14 review UI already transparently serve whatever `TtsOutput.audio_path`/`duration_ms` currently point to.
- The `±15%` stretch bound (`0.85`–`1.15`) is a fixed module-level constant, not user-facing configuration.
- Each segment is aligned independently, toward its own `start_ms`/`end_ms` window only — never truncate audio, never cascade timing adjustments across segments.
- A per-segment alignment failure logs a warning and leaves that segment's existing `TtsOutput` row untouched; it does not fail the stage (graceful degrade, mirroring Phase 12's refinement posture — not Phase 13's TTS posture).
- Follow this codebase's established ffmpeg-wrapper conventions exactly: argument-list `subprocess.run` (never `shell=True`), explicit timeout, a structured exception carrying only a short generic `reason` (never log full paths, part 15), pure I/O (the module knows only paths/durations, never `Settings` or ids).
- Test ffmpeg-level code against real, tiny synthetic WAV fixtures and real `ffmpeg` subprocess calls — this codebase only fakes AI *model* providers, never deterministic ffmpeg operations.

---

## Task 1: `align_audio` ffmpeg wrapper

**Files:**
- Create: `backend/app/infrastructure/ffmpeg/audio_alignment.py`
- Test: `backend/tests/unit/test_ffmpeg_audio_alignment.py`

**Interfaces:**
- Consumes: `backend.app.infrastructure.ffmpeg.wav_writer.write_wav(samples: tuple[int, ...], sample_rate: int, output_path: Path) -> None` (existing, unchanged).
- Produces: `AudioAlignmentError(Exception)` (carries `.reason: str`), `AlignedAudio` (frozen dataclass: `output_path: Path`, `duration_ms: int`, `within_ceiling: bool`), `align_audio(source_wav: Path, output_path: Path, target_duration_ms: int, ceiling_ms: int, *, max_stretch_ratio: float = 0.15, timeout: float = 30.0) -> AlignedAudio`. Task 2's `AudioAlignmentWorker` calls this directly.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/unit/test_ffmpeg_audio_alignment.py`:

```python
"""Audio-alignment wrapper tests against real, tiny WAV fixtures (parts 07, 09, 22).

Builds small mono 16-bit PCM WAV files directly with the stdlib ``wave``
module (matching ``test_ffmpeg_waveform.py``'s posture) so source
durations are exactly known, but still exercises real ffmpeg ``atempo``
subprocess calls for the stretch/compress path — this project only fakes
AI *model* providers, never deterministic ffmpeg operations.
"""

import array
import wave
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.audio_alignment import (
    AudioAlignmentError,
    align_audio,
)

_TOLERANCE_MS = 100  # matches the design's own +-100ms sync target


def _write_wav(path: Path, sample_count: int, *, sample_rate: int = 16000) -> None:
    """Write a mono 16-bit PCM WAV of exactly ``sample_count`` samples."""
    samples = array.array("h", [1000] * sample_count)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())


def test_align_audio_within_bound_stretch_slows_down_toward_longer_target(
    tmp_path: Path,
) -> None:
    """Source shorter than target, but within +-15%, stretches to fit."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=16000)  # 1000 ms at 16kHz
    output = tmp_path / "aligned.wav"

    result = align_audio(source, output, target_duration_ms=1100, ceiling_ms=5000)

    assert output.is_file()
    assert abs(result.duration_ms - 1100) <= _TOLERANCE_MS
    assert result.within_ceiling is True


def test_align_audio_within_bound_compress_speeds_up_toward_shorter_target(
    tmp_path: Path,
) -> None:
    """Source longer than target, but within +-15%, compresses to fit."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=16000)  # 1000 ms
    output = tmp_path / "aligned.wav"

    result = align_audio(source, output, target_duration_ms=900, ceiling_ms=5000)

    assert output.is_file()
    assert abs(result.duration_ms - 900) <= _TOLERANCE_MS
    assert result.within_ceiling is True


def test_align_audio_pads_with_silence_when_target_exceeds_stretch_bound(
    tmp_path: Path,
) -> None:
    """A target far longer than the +-15% bound allows stretches to the bound, then pads."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=16000)  # 1000 ms
    output = tmp_path / "aligned.wav"

    # target 2000ms is far beyond what a 15%-bounded stretch of 1000ms can
    # reach (max ~1176ms) -> stretched to the bound, then padded with
    # silence to land exactly on the target.
    result = align_audio(source, output, target_duration_ms=2000, ceiling_ms=5000)

    assert output.is_file()
    assert result.duration_ms == 2000
    assert result.within_ceiling is True


def test_align_audio_overflow_within_ceiling_is_never_truncated(
    tmp_path: Path,
) -> None:
    """Audio still longer than target after max compression is kept whole if it fits the ceiling."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=32000)  # 2000 ms
    output = tmp_path / "aligned.wav"

    # target 1000ms is far below what a 15%-bounded compression of 2000ms
    # can reach (min ~1739ms) -> compressed to the bound, still > target,
    # left as-is rather than truncated.
    result = align_audio(source, output, target_duration_ms=1000, ceiling_ms=2000)

    assert output.is_file()
    assert result.duration_ms > 1000
    assert result.within_ceiling is True  # ~1739ms fits within the 2000ms ceiling


def test_align_audio_overflow_past_ceiling_is_flagged_not_truncated(
    tmp_path: Path,
) -> None:
    """Audio that overflows even past the ceiling is kept whole but flagged."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=32000)  # 2000 ms
    output = tmp_path / "aligned.wav"

    result = align_audio(source, output, target_duration_ms=1000, ceiling_ms=1500)

    assert output.is_file()
    assert result.within_ceiling is False
    assert result.duration_ms > 1500  # never truncated despite exceeding the ceiling


def test_align_audio_exact_match_needs_no_stretch(tmp_path: Path) -> None:
    """A source whose duration already matches the target passes through unchanged."""
    source = tmp_path / "source.wav"
    _write_wav(source, sample_count=16000)  # 1000 ms
    output = tmp_path / "aligned.wav"

    result = align_audio(source, output, target_duration_ms=1000, ceiling_ms=5000)

    assert output.is_file()
    assert abs(result.duration_ms - 1000) <= _TOLERANCE_MS
    assert result.within_ceiling is True


def test_align_audio_missing_source_raises_structured_error(tmp_path: Path) -> None:
    """A nonexistent source file raises AudioAlignmentError, not a raw exception."""
    with pytest.raises(AudioAlignmentError):
        align_audio(
            tmp_path / "nonexistent.wav",
            tmp_path / "out.wav",
            target_duration_ms=1000,
            ceiling_ms=5000,
        )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run python -m pytest backend/tests/unit/test_ffmpeg_audio_alignment.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.app.infrastructure.ffmpeg.audio_alignment'`

- [ ] **Step 3: Implement `align_audio`**

Create `backend/app/infrastructure/ffmpeg/audio_alignment.py`:

```python
"""FFmpeg audio-alignment subprocess wrapper (Phase 15; parts 07 Stage 14, 09, 22).

Conservatively stretches or compresses a segment's synthesized Khmer WAV
toward its original segment's duration via ffmpeg's ``atempo`` filter,
then pads with trailing silence to close any remaining gap. Mirrors
``audio_extraction.py``'s subprocess-safety conventions (argument list,
never ``shell=True``, explicit timeout) and ``waveform.py``'s pure-I/O
posture: this module knows only WAV paths and durations, never
``Settings``, a video id, or a segment id — the caller (the Task 2
worker) decides where the output file lives and which segment it
belongs to, and must ensure ``output_path``'s parent directory already
exists (this module performs no path management, mirroring
``wav_writer.write_wav``'s same posture).
"""

import array
import logging
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

from backend.app.infrastructure.ffmpeg.wav_writer import write_wav

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 30.0

#: Conservative bound on ffmpeg's `atempo` speed multiplier (Phase 15
#: design decision): a segment's audio is stretched/compressed by at most
#: 15% before speech starts sounding distorted; anything beyond that is
#: absorbed by silence padding (if short) or left as-is (if long, never
#: truncated).
_DEFAULT_MAX_STRETCH_RATIO = 0.15

_SIGNED_16BIT_TYPECODE = "h"
_SAMPLE_WIDTH_BYTES = 2


class AudioAlignmentError(Exception):
    """Raised when a segment's audio cannot be aligned.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class AlignedAudio:
    """One segment's alignment result.

    ``within_ceiling`` is ``False`` when the aligned audio is still
    longer than the caller's ``ceiling_ms`` even after the bounded
    stretch — the caller (Task 2's worker) uses this to log a sync
    warning; the audio itself is never truncated either way.
    """

    output_path: Path
    duration_ms: int
    within_ceiling: bool


def _read_wav(wav_path: Path) -> tuple[array.array[int], int, int]:
    """Return (samples, sample_rate, duration_ms) for a mono 16-bit PCM WAV.

    Mirrors ``waveform.py``'s ``_read_mono_samples`` exactly — every
    ``TtsOutput`` WAV is written by ``write_wav`` (mono, 16-bit PCM), the
    same format this reads.
    """
    try:
        with wave.open(str(wav_path), "rb") as wav_file:
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
            raw = wav_file.readframes(frame_count)
    except (wave.Error, OSError) as exc:
        raise AudioAlignmentError("could not read synthesized audio") from exc

    if sample_width != _SAMPLE_WIDTH_BYTES:
        raise AudioAlignmentError("unsupported PCM sample width")

    samples: array.array[int] = array.array(_SIGNED_16BIT_TYPECODE)
    samples.frombytes(raw)
    duration_ms = (
        int(round((frame_count / sample_rate) * 1000)) if sample_rate else 0
    )
    return samples, sample_rate, duration_ms


def _run_atempo(
    source_path: Path,
    output_path: Path,
    ratio: float,
    sample_rate: int,
    timeout: float,
) -> None:
    """Apply ffmpeg's ``atempo`` filter at ``ratio``, writing ``output_path``.

    Forces ``-ac 1 -ar <sample_rate>`` so the stretched WAV stays mono at
    the source's own rate (``atempo`` only changes tempo, not channel
    count or sample rate, but ffmpeg's WAV output defaults could
    otherwise drift from what ``_read_wav`` expects).
    """
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-i",
                str(source_path),
                "-filter:a",
                f"atempo={ratio}",
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioAlignmentError("ffmpeg atempo timed out") from exc
    except OSError as exc:
        raise AudioAlignmentError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise AudioAlignmentError("ffmpeg atempo exited with a non-zero status")


def align_audio(
    source_wav: Path,
    output_path: Path,
    target_duration_ms: int,
    ceiling_ms: int,
    *,
    max_stretch_ratio: float = _DEFAULT_MAX_STRETCH_RATIO,
    timeout: float = _DEFAULT_TIMEOUT_SECONDS,
) -> AlignedAudio:
    """Align ``source_wav`` toward ``target_duration_ms``, writing ``output_path``.

    1. Reads ``source_wav``'s actual duration.
    2. Computes ffmpeg ``atempo``'s speed multiplier as
       ``actual_duration_ms / target_duration_ms`` (not the reverse —
       ``atempo=2.0`` plays twice as fast, i.e. half the duration, so
       producing ``target_duration_ms`` from ``actual_duration_ms``
       requires ``actual/target``), clamped to
       ``[1 - max_stretch_ratio, 1 + max_stretch_ratio]``.
    3. Applies ``atempo`` at that ratio, unless it rounds to exactly
       ``1.0`` (no change needed).
    4. If the result is still shorter than ``target_duration_ms``, pads
       with trailing silence to match exactly.
    5. If still longer, leaves it as-is either way (never truncates
       speech) — ``within_ceiling`` reports whether it still fits before
       ``ceiling_ms`` (typically the next segment's start time, or the
       video's duration for the last segment).

    Raises :class:`AudioAlignmentError` if ``source_wav`` cannot be read,
    has zero duration, or the ffmpeg subprocess fails.
    """
    samples, sample_rate, actual_duration_ms = _read_wav(source_wav)
    if actual_duration_ms == 0:
        raise AudioAlignmentError("source audio has zero duration")

    raw_ratio = actual_duration_ms / target_duration_ms
    ratio = min(max(raw_ratio, 1 - max_stretch_ratio), 1 + max_stretch_ratio)

    if ratio == 1.0:
        working_samples = samples
        working_rate = sample_rate
        working_duration_ms = actual_duration_ms
    else:
        stretched_path = output_path.parent / f"{output_path.stem}.stretched.wav"
        _run_atempo(source_wav, stretched_path, ratio, sample_rate, timeout)
        working_samples, working_rate, working_duration_ms = _read_wav(
            stretched_path
        )
        stretched_path.unlink(missing_ok=True)

    if working_duration_ms < target_duration_ms:
        pad_sample_count = round(
            (target_duration_ms - working_duration_ms) / 1000 * working_rate
        )
        final_samples: tuple[int, ...] = tuple(working_samples) + (0,) * pad_sample_count
        final_duration_ms = target_duration_ms
    else:
        final_samples = tuple(working_samples)
        final_duration_ms = working_duration_ms

    write_wav(final_samples, working_rate, output_path)

    return AlignedAudio(
        output_path=output_path,
        duration_ms=final_duration_ms,
        within_ceiling=final_duration_ms <= ceiling_ms,
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run python -m pytest backend/tests/unit/test_ffmpeg_audio_alignment.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Run the backend quality gate**

Run: `uv run --extra dev python -m ruff check backend/app/infrastructure/ffmpeg/audio_alignment.py backend/tests/unit/test_ffmpeg_audio_alignment.py && uv run python -m mypy backend`
Expected: no errors

- [ ] **Step 6: Commit**

```bash
git add backend/app/infrastructure/ffmpeg/audio_alignment.py backend/tests/unit/test_ffmpeg_audio_alignment.py
git commit -m "feat(backend): add align_audio ffmpeg wrapper for Phase 15"
```

---

## Task 2: `AudioAlignmentWorker`

**Files:**
- Create: `backend/app/workers/audio_alignment_worker.py`
- Modify: `backend/app/workers/registry.py`
- Test: `backend/tests/integration/test_stage_workers.py`

**Interfaces:**
- Consumes: `align_audio`/`AlignedAudio`/`AudioAlignmentError` (Task 1), `SqliteJobRepository.get`/`SqliteVideoRepository.get`/`SqliteTranscriptRepository.list_for_video`/`.list_segments`/`SqliteTranslationRepository.list_for_transcript`/`.list_tts_outputs`/`.save_tts_output` (all existing, unchanged), `get_settings().data_directory` (existing), `compute_sha256` (existing, `infrastructure/filesystem/checksum.py`), `StageContext`/`StageResult`/`StageOutcome`/`StageWorker` (existing, `workers/stage.py`/`workers/context.py`).
- Produces: `AudioAlignmentWorker` (a `StageWorker` with `stage = Stage.AUDIO_ALIGNMENT`), registered in `default_stage_registry()`.

- [ ] **Step 1: Write the failing tests**

Add this section to `backend/tests/integration/test_stage_workers.py`, after the existing TTS section (after `test_tts_worker_fails_when_job_record_missing`, end of file). First add the new import alongside the file's existing worker imports:

```python
from backend.app.workers.audio_alignment_worker import AudioAlignmentWorker
```

Then add the test section:

```python


# -- AudioAlignmentWorker -----------------------------------------------


def _seed_alignment_video(
    tmp_path: Path,
    segments: list[tuple[int, int, str]],
    *,
    video_duration_ms: int = 10_000,
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + job + transcript+segments for the alignment stage."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename=source.name,
                source_path=str(source),
                width=64,
                height=48,
                fps=10.0,
                duration_ms=video_duration_ms,
                video_codec="h264",
                audio_codec="aac",
                checksum="abc123",
            )
        )
    job_id = _seed_job(video.id, stage=Stage.AUDIO_ALIGNMENT)
    transcript_id = _seed_transcript(video.id, segments)
    return video.id, job_id, transcript_id


def _seed_alignment_translation_and_tts_output(
    transcript_id: UUID,
    segment_id: UUID,
    tmp_path: Path,
    *,
    sample_count: int = 16_000,
    sample_rate: int = 16_000,
    label: str,
) -> tuple[Translation, TtsOutput]:
    """Persist one Translation + a real WAV file + its TtsOutput row.

    Mirrors what real translation/tts stage runs would already have
    persisted before the alignment stage runs — a real, readable WAV
    file (not a byte-string placeholder), since ``align_audio`` actually
    reads it.
    """
    with session_scope() as session:
        segment = next(
            s
            for s in SqliteTranscriptRepository(session).list_segments(
                transcript_id
            )
            if s.id == segment_id
        )
        translation = SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment_id,
                source_text=segment.text,
                translated_text=f"khmer-{label}",
                provider="fake-tts",
            )
        )
    wav_path = tmp_path / f"tts-{label}.wav"
    samples = array.array("h", [1000] * sample_count)
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    with session_scope() as session:
        tts_output = SqliteTranslationRepository(session).save_tts_output(
            TtsOutput(
                translation_id=translation.id,
                audio_path=str(wav_path),
                duration_ms=round(sample_count / sample_rate * 1000),
                checksum=compute_sha256(wav_path),
            )
        )
    return translation, tts_output


def _run_audio_alignment_worker(
    job_id: UUID,
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.AUDIO_ALIGNMENT,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(AudioAlignmentWorker().run(context))
    return result, progress_calls


def test_audio_alignment_worker_refines_tts_output_in_place(
    tmp_path: Path,
) -> None:
    """A successful alignment overwrites the same TtsOutput row's audio/duration."""
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_100, "hello")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    translation, tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id,
        segments[0].id,
        tmp_path,
        sample_count=16_000,  # 1000ms source, target is 1100ms (segment span)
        label="a",
    )
    original_id = tts_output.id
    original_path = tts_output.audio_path

    result, progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        outputs = SqliteTranslationRepository(session).list_tts_outputs(
            translation.id
        )
    assert len(outputs) == 1
    refined = outputs[0]
    assert refined.id == original_id  # same row, refined in place
    assert refined.audio_path != original_path  # new file under audio_alignment/
    assert Path(refined.audio_path).is_file()
    assert abs(refined.duration_ms - 1_100) <= 100
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 1}


def test_audio_alignment_worker_uses_next_segment_start_as_ceiling(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A segment's ceiling is the next segment's start_ms, not the video's end.

    Segment 1 spans 0-900ms with a 2000ms source WAV. Even at the max
    15% compression bound (floor ~1739ms — well beyond ffmpeg's rounding
    tolerance either side of that estimate), the aligned audio still
    overflows the 1000ms gap before segment 2 starts, but comfortably
    fits before the video's 10000ms end. The worker only logs an
    overflow warning when the aligned audio exceeds its *ceiling*; if it
    used the video's duration as that ceiling instead of the next
    segment's start_ms, no warning would fire. Asserting the warning
    DOES fire — via `caplog`, since `within_ceiling` isn't otherwise
    exposed outside the worker — proves the neighbor-based ceiling was
    actually used.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path,
        [(0, 900, "first"), (1_000, 2_000, "second")],
        video_duration_ms=10_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _translation, _tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=32_000, label="first"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert any(
        "overflows past its sync ceiling" in record.message
        for record in caplog.records
    )


def test_audio_alignment_worker_last_segment_uses_video_duration_as_ceiling(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The last (only) segment's ceiling falls back to the video's duration_ms.

    There is no next segment to supply a ceiling, so this segment's
    aligned audio must be checked against `video_duration_ms` instead.
    The source WAV is 2000ms against a 1000ms target — even at the max
    15% compression bound (floor ~1739ms), it deliberately overflows a
    video duration set to 1500ms. If the worker instead used no ceiling
    (or an unbounded one) for the last segment, no warning would fire;
    asserting it DOES fire proves `video_duration_ms` was actually used.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "only")], video_duration_ms=1_500
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    translation, _tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=32_000, label="only"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        outputs = SqliteTranslationRepository(session).list_tts_outputs(
            translation.id
        )
    assert len(outputs) == 1
    assert any(
        "overflows past its sync ceiling" in record.message
        for record in caplog.records
    )


def test_audio_alignment_worker_degrades_gracefully_on_one_segment_failure(
    tmp_path: Path,
) -> None:
    """One segment's alignment failure leaves its TtsOutput untouched, others proceed.

    Forces a failure by pointing one segment's TtsOutput.audio_path at a
    nonexistent file (align_audio raises AudioAlignmentError reading it)
    while a second, valid segment succeeds normally.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path,
        [(0, 1_000, "broken"), (2_000, 3_000, "ok")],
        video_duration_ms=10_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    broken_translation, broken_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=16_000, label="broken"
    )
    ok_translation, _ok_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[1].id, tmp_path, sample_count=16_000, label="ok"
    )
    # Corrupt the first segment's audio file after seeding so align_audio
    # fails reading it (wave.Error), while the DB row still points at it.
    Path(broken_output.audio_path).write_bytes(b"not-a-real-wav")

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED  # stage itself still completes
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        broken_outputs = repository.list_tts_outputs(broken_translation.id)
        ok_outputs = repository.list_tts_outputs(ok_translation.id)
    assert len(broken_outputs) == 1
    assert broken_outputs[0].id == broken_output.id
    assert broken_outputs[0].audio_path == broken_output.audio_path  # untouched
    assert len(ok_outputs) == 1
    assert Path(ok_outputs[0].audio_path).is_file()
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 1}  # only the "ok" segment counted


def test_audio_alignment_worker_skips_segment_with_no_translation(
    tmp_path: Path,
) -> None:
    """A segment with no Translation yet is skipped, not an error."""
    _video_id, job_id, _transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "untranslated")]
    )

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_segment_with_no_tts_output(
    tmp_path: Path,
) -> None:
    """A segment with a Translation but no TtsOutput yet is skipped, not an error."""
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "no-audio-yet")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
        SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segments[0].id,
                source_text="no-audio-yet",
                translated_text="khmer-text",
                provider="fake-translation",
            )
        )

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A video with no transcript at all completes with nothing aligned."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.AUDIO_ALIGNMENT)

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with zero segments completes with nothing aligned."""
    _video_id, job_id, _transcript_id = _seed_alignment_video(tmp_path, [])

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_fails_when_job_record_missing() -> None:
    """A nonexistent job id fails with INVALID_MEDIA, not a crash."""
    result, _progress_calls = _run_audio_alignment_worker(uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
```

This test section needs `array`, `wave`, and `logging`. `wave` is already imported at the top of the file (used by other sections); `array` and `logging` are not — add `import array` and `import logging` to the file's existing top-of-file `import` block (alongside `import asyncio`, `import json`, `import wave`).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run python -m pytest backend/tests/integration/test_stage_workers.py -k audio_alignment -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.app.workers.audio_alignment_worker'`

- [ ] **Step 3: Implement `AudioAlignmentWorker`**

Create `backend/app/workers/audio_alignment_worker.py`:

```python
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
```

- [ ] **Step 4: Register the worker in the stage registry**

In `backend/app/workers/registry.py`, add the import alongside the file's other worker imports:

```python
from backend.app.workers.audio_alignment_worker import AudioAlignmentWorker
```

Update the `default_stage_registry` docstring — it currently says "every later stage (audio alignment, rendering, export) still runs the no-op placeholder":

```python
def default_stage_registry() -> StageRegistry:
    """Build a registry with a no-op worker for every stage but seven.

    ``validate`` and ``extract_audio`` get their real FFmpeg-backed
    workers (ADR-0010), ``speech_recognition`` its real provider-backed
    worker (ADR-0011), ``speaker_detection`` its real diarization-backed
    worker (ADR-0012), ``translation`` its real translation-provider-
    backed worker (ADR-0013), ``tts`` its real TTS-provider-backed worker
    (ADR-0015), and ``audio_alignment`` its real FFmpeg-backed worker
    (Phase 15) — each wired to its registry-resolved provider where one
    applies, construction fully lazy so no model loads here; every later
    stage (rendering, export) still runs the no-op placeholder until
    later phases replace them one at a time (part 10, Risks).
    """
```

Add the registration line directly after the `TtsWorker` registration (after `registry.register(TtsWorker(default_provider_registry().get_tts()))`):

```python
    registry.register(AudioAlignmentWorker())
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run python -m pytest backend/tests/integration/test_stage_workers.py -k audio_alignment -v`
Expected: PASS (9 tests)

- [ ] **Step 6: Run the full backend quality gate**

Run: `uv run --extra dev python -m ruff check . && uv run python -m mypy backend && uv run python -m pytest -q`
Expected: no errors, all tests pass

- [ ] **Step 7: Commit**

```bash
git add backend/app/workers/audio_alignment_worker.py backend/app/workers/registry.py backend/tests/integration/test_stage_workers.py
git commit -m "feat(backend): AudioAlignmentWorker replaces the audio_alignment no-op"
```

---

## Final verification

- [ ] **Run the full backend gate:** `uv run --extra dev python -m ruff check . && uv run python -m mypy backend && uv run python -m pytest -q`
- [ ] **Live check:** follow this project's established CDP-driven technique (Phases 8–14): launch the dev Electron shell; since the synthetic test video produces zero real segments, this stage's zero-segments skip path is what the live UI actually exercises (the same expected limitation every phase since 8 has hit). Verify the primary alignment path directly instead: seed a real `Translation` + real synthesized `TtsOutput` WAV, run the real `AudioAlignmentWorker` against a real database, confirm the `TtsOutput` row's `audio_path`/`duration_ms`/checksum genuinely changed and the new WAV is valid (`ffprobe`).
- [ ] **Update `TASKS.md`/`ROADMAP.md`:** mark Phase 15 complete per this project's established closure pattern ("docs: close Phase 15, plan Phase 16" commit) — remember ROADMAP.md's phase table/names are canonical and never renamed (Phase 14's closure got this wrong once already; see `TASKS.md`'s Current Sprint Notes for that correction). Phase 15's own name, "Audio Synchronization," already matches what shipped, so no scope-name caveat is needed in its Deliverables the way Phase 14's needed one.
