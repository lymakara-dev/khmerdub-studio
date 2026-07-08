"""WAV-writing helper tests (ADR-0015, part 22).

Writes known 16-bit PCM samples, reads the file back with stdlib
``wave`` (independently of the module under test's own dependencies),
and asserts every format field and sample value round-trips exactly.
"""

import array
import wave
from pathlib import Path

from backend.app.infrastructure.ffmpeg.wav_writer import write_wav


def _read_back(path: Path) -> tuple[int, int, int, bytes]:
    """Return (channels, sample_width, sample_rate, raw_frames) via stdlib ``wave``."""
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()
        raw = wav_file.readframes(frame_count)
    return channels, sample_width, sample_rate, raw


def test_write_wav_round_trips_sample_rate_and_format(tmp_path: Path) -> None:
    """The written file is mono, 16-bit PCM, at the requested sample rate."""
    output_path = tmp_path / "segment.wav"

    write_wav((0, 100, -100, 32767, -32768), 16000, output_path)

    channels, sample_width, sample_rate, _ = _read_back(output_path)
    assert channels == 1
    assert sample_width == 2
    assert sample_rate == 16000


def test_write_wav_round_trips_sample_values(tmp_path: Path) -> None:
    """The exact int16 sample sequence round-trips through the WAV file."""
    output_path = tmp_path / "segment.wav"
    samples = (0, 1000, -1000, 32767, -32768, 12345, -12345)

    write_wav(samples, 16000, output_path)

    _, _, _, raw = _read_back(output_path)
    decoded = array.array("h")
    decoded.frombytes(raw)
    assert tuple(decoded) == samples


def test_write_wav_empty_samples_produces_a_valid_zero_length_file(
    tmp_path: Path,
) -> None:
    """Zero samples still produce a readable WAV file with no frames."""
    output_path = tmp_path / "empty.wav"

    write_wav((), 16000, output_path)

    channels, sample_width, sample_rate, raw = _read_back(output_path)
    assert channels == 1
    assert sample_width == 2
    assert sample_rate == 16000
    assert raw == b""


def test_write_wav_respects_a_different_sample_rate(tmp_path: Path) -> None:
    """The sample rate argument is written verbatim, not hardcoded."""
    output_path = tmp_path / "other_rate.wav"

    write_wav((1, 2, 3), 22050, output_path)

    _, _, sample_rate, _ = _read_back(output_path)
    assert sample_rate == 22050
