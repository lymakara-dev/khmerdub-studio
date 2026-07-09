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
        silence_pad = (0,) * pad_sample_count
        final_samples: tuple[int, ...] = tuple(working_samples) + silence_pad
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
