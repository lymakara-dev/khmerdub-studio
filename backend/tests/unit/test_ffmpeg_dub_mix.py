"""Dub-mix wrapper tests against real, tiny WAV fixtures (ADR-0016; parts 07, 09, 22).

Builds small mono 16-bit PCM WAVs directly with the stdlib ``wave``
module (matching ``test_ffmpeg_audio_alignment.py``'s posture) so
segment durations and content are exactly known, then exercises real
ffmpeg ``anullsrc``/``adelay``/``amix``/``loudnorm`` subprocess calls —
this project only fakes AI *model* providers, never deterministic
ffmpeg operations.
"""

import array
import math
import re
import subprocess
import wave
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.dub_mix import (
    DUB_TRACK_SAMPLE_RATE,
    DubMixError,
    DubSegment,
    default_mix_timeout,
    mix_dub_track,
)

_DURATION_TOLERANCE_MS = 50
_SILENCE_PEAK_CEILING = 100  # int16 amplitude regarded as silence
_TONE_PEAK_FLOOR = 1000  # int16 amplitude regarded as audible tone


def _write_tone_wav(
    path: Path, duration_ms: int, *, sample_rate: int = 24000
) -> Path:
    """Write a mono 16-bit PCM sine-tone WAV of exactly ``duration_ms``."""
    sample_count = int(sample_rate * duration_ms / 1000)
    samples = array.array(
        "h",
        (
            int(8000 * math.sin(2 * math.pi * 220 * index / sample_rate))
            for index in range(sample_count)
        ),
    )
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    return path


def _read_mix(path: Path) -> tuple[array.array[int], int, int]:
    """Return (samples, sample_rate, duration_ms) of the mixed WAV."""
    with wave.open(str(path), "rb") as wav_file:
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()
        assert wav_file.getnchannels() == 1
        raw = wav_file.readframes(frame_count)
    samples: array.array[int] = array.array("h")
    samples.frombytes(raw)
    duration_ms = int(round(frame_count / sample_rate * 1000))
    return samples, sample_rate, duration_ms


def _peak_between(
    samples: array.array[int], sample_rate: int, start_ms: int, end_ms: int
) -> int:
    """Return the absolute peak amplitude within a millisecond window."""
    window = samples[
        int(sample_rate * start_ms / 1000) : int(sample_rate * end_ms / 1000)
    ]
    if not window:
        return 0
    return max(max(window), -min(window))


def test_mix_places_segment_at_its_start_offset(tmp_path: Path) -> None:
    """A segment at 1000 ms is silent before, audible after, silent past."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=500)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=1000)],
        output,
        duration_ms=3000,
    )

    samples, sample_rate, duration_ms = _read_mix(output)
    assert sample_rate == DUB_TRACK_SAMPLE_RATE
    assert abs(duration_ms - 3000) <= _DURATION_TOLERANCE_MS
    assert _peak_between(samples, sample_rate, 0, 900) < _SILENCE_PEAK_CEILING
    assert _peak_between(samples, sample_rate, 1100, 1400) > _TONE_PEAK_FLOOR
    assert _peak_between(samples, sample_rate, 1700, 3000) < _SILENCE_PEAK_CEILING


def test_mix_output_is_48khz_mono_wav(tmp_path: Path) -> None:
    """The dub track is 48 kHz regardless of the segments' own rates."""
    segment_wav = _write_tone_wav(
        tmp_path / "seg.wav", duration_ms=400, sample_rate=16000
    )
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=0)], output, duration_ms=1000
    )

    _, sample_rate, _ = _read_mix(output)
    assert sample_rate == DUB_TRACK_SAMPLE_RATE


def test_overlapping_segments_mix_without_truncation(tmp_path: Path) -> None:
    """Two overlapping segments both remain audible through the overlap."""
    first = _write_tone_wav(tmp_path / "first.wav", duration_ms=600)
    second = _write_tone_wav(tmp_path / "second.wav", duration_ms=600)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [
            DubSegment(wav_path=first, start_ms=500),
            DubSegment(wav_path=second, start_ms=800),
        ],
        output,
        duration_ms=2000,
    )

    samples, sample_rate, duration_ms = _read_mix(output)
    assert abs(duration_ms - 2000) <= _DURATION_TOLERANCE_MS
    # audible across the whole 500-1400 ms span the two segments cover,
    # including the 800-1100 ms overlap window
    assert _peak_between(samples, sample_rate, 850, 1050) > _TONE_PEAK_FLOOR
    assert _peak_between(samples, sample_rate, 550, 750) > _TONE_PEAK_FLOOR
    assert _peak_between(samples, sample_rate, 1150, 1350) > _TONE_PEAK_FLOOR
    assert _peak_between(samples, sample_rate, 0, 450) < _SILENCE_PEAK_CEILING


def test_segment_overflowing_past_video_end_extends_the_track(
    tmp_path: Path,
) -> None:
    """Overflow past the base's duration extends the mix, never truncated."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=500)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=2800)],
        output,
        duration_ms=3000,
    )

    samples, sample_rate, duration_ms = _read_mix(output)
    assert abs(duration_ms - 3300) <= _DURATION_TOLERANCE_MS
    assert _peak_between(samples, sample_rate, 3050, 3250) > _TONE_PEAK_FLOOR


def test_sparse_segments_still_produce_full_video_duration(
    tmp_path: Path,
) -> None:
    """The silent base guarantees the track lasts the video's duration."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=200)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=0)], output, duration_ms=5000
    )

    _, _, duration_ms = _read_mix(output)
    assert abs(duration_ms - 5000) <= _DURATION_TOLERANCE_MS


def test_loudnorm_lands_the_dense_track_near_target_loudness(
    tmp_path: Path,
) -> None:
    """A tone spanning the whole track measures close to -16 LUFS."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=3000)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=0)], output, duration_ms=3000
    )

    # Measure with ffmpeg's own EBU R128 meter (test-only measurement;
    # the module under test never parses ffmpeg output).
    command = ["ffmpeg", "-hide_banner", "-i", str(output)]
    command += ["-af", "ebur128", "-f", "null", "-"]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    # Parse the final summary block, not the per-frame progress lines.
    summary = result.stderr.rsplit("Integrated loudness:", 1)[-1]
    match = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", summary)
    assert match is not None
    integrated_lufs = float(match.group(1))
    assert abs(integrated_lufs - (-16.0)) <= 1.5


def test_filter_script_is_removed_on_success(tmp_path: Path) -> None:
    """The -filter_complex_script file is cleaned up after a good mix."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=300)
    output = tmp_path / "dub.wav"

    mix_dub_track(
        [DubSegment(wav_path=segment_wav, start_ms=0)], output, duration_ms=1000
    )

    assert not list(tmp_path.glob("*.filter_complex"))


def test_filter_script_is_preserved_on_failure(tmp_path: Path) -> None:
    """A failed mix keeps the script file for diagnostics (rendering spec)."""
    corrupt = tmp_path / "seg.wav"
    corrupt.write_bytes(b"not-a-real-wav" * 20)
    output = tmp_path / "dub.wav"

    with pytest.raises(DubMixError):
        mix_dub_track(
            [DubSegment(wav_path=corrupt, start_ms=0)], output, duration_ms=1000
        )

    assert (tmp_path / "dub.filter_complex").is_file()


def test_missing_segment_wav_raises_structured_error(tmp_path: Path) -> None:
    """A nonexistent segment WAV raises DubMixError, not a raw exception."""
    with pytest.raises(DubMixError):
        mix_dub_track(
            [DubSegment(wav_path=tmp_path / "missing.wav", start_ms=0)],
            tmp_path / "dub.wav",
            duration_ms=1000,
        )


def test_no_segments_raises_structured_error(tmp_path: Path) -> None:
    """An empty segment list is rejected before any subprocess runs."""
    with pytest.raises(DubMixError):
        mix_dub_track([], tmp_path / "dub.wav", duration_ms=1000)


def test_non_positive_duration_raises_structured_error(tmp_path: Path) -> None:
    """A zero/negative track duration is rejected."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=300)

    with pytest.raises(DubMixError):
        mix_dub_track(
            [DubSegment(wav_path=segment_wav, start_ms=0)],
            tmp_path / "dub.wav",
            duration_ms=0,
        )


def test_negative_start_offset_raises_structured_error(tmp_path: Path) -> None:
    """A negative segment placement is rejected."""
    segment_wav = _write_tone_wav(tmp_path / "seg.wav", duration_ms=300)

    with pytest.raises(DubMixError):
        mix_dub_track(
            [DubSegment(wav_path=segment_wav, start_ms=-10)],
            tmp_path / "dub.wav",
            duration_ms=1000,
        )


def test_default_mix_timeout_scales_with_duration() -> None:
    """Longer tracks get proportionally longer subprocess timeouts."""
    short = default_mix_timeout(1_000)
    long = default_mix_timeout(3_600_000)

    assert long > short > 0
