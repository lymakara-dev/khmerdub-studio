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
    """Target exceeds bound, stretches to bound, then pads with silence."""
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
    """Overflow within ceiling is kept whole and not truncated."""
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
