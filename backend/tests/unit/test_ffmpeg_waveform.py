"""Waveform peak-computation tests (ADR-0010, part 22).

Builds small mono 16-bit PCM WAV files directly with the stdlib ``wave``
module (not real ffmpeg output) so peak values are exactly known and the
suite stays fast and deterministic — the format this module reads is
exactly ``extract_audio``'s (mono, 16-bit PCM), so a hand-built WAV of the
same shape is a faithful, precise substitute for asserting on peak *shape*
without depending on ffmpeg/codec rounding (part 14, Test Data).
"""

import array
import json
import wave
from pathlib import Path

from backend.app.infrastructure.ffmpeg.waveform import compute_waveform


def _write_wav(
    path: Path, samples: list[int], *, sample_rate: int = 16000
) -> None:
    """Write a mono 16-bit PCM WAV file with the given sample values."""
    data = array.array("h", samples)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(data.tobytes())


def test_waveform_silence_produces_near_zero_peaks(tmp_path: Path) -> None:
    """A silent (all-zero) WAV yields peaks that are all zero."""
    wav_path = tmp_path / "silence.wav"
    _write_wav(wav_path, [0] * 4000)
    output_path = tmp_path / "silence.json"

    compute_waveform(wav_path, output_path)

    payload = json.loads(output_path.read_text())
    assert payload["sampleRate"] == 16000
    assert len(payload["peaks"]) == 1000
    assert all(peak == [0, 0] for peak in payload["peaks"])


def test_waveform_tone_produces_larger_peaks_than_silence(tmp_path: Path) -> None:
    """A full-amplitude square wave yields much larger peaks than silence."""
    tone_samples = [16000 if i % 4 < 2 else -16000 for i in range(4000)]
    wav_path = tmp_path / "tone.wav"
    _write_wav(wav_path, tone_samples)
    output_path = tmp_path / "tone.json"

    compute_waveform(wav_path, output_path)

    payload = json.loads(output_path.read_text())
    assert len(payload["peaks"]) == 1000
    max_abs_peak = max(abs(value) for pair in payload["peaks"] for value in pair)
    assert max_abs_peak >= 15000


def test_waveform_exactly_bucket_count_samples(tmp_path: Path) -> None:
    """Exactly 1000 samples produce exactly 1000 one-sample buckets."""
    wav_path = tmp_path / "exact.wav"
    _write_wav(wav_path, list(range(1000)))
    output_path = tmp_path / "exact.json"

    compute_waveform(wav_path, output_path)

    payload = json.loads(output_path.read_text())
    assert len(payload["peaks"]) == 1000
    assert payload["peaks"][0] == [0, 0]
    assert payload["peaks"][-1] == [999, 999]


def test_waveform_short_clip_produces_fewer_than_1000_peaks(
    tmp_path: Path,
) -> None:
    """A clip with fewer PCM samples than the bucket count degrades gracefully."""
    wav_path = tmp_path / "short.wav"
    _write_wav(wav_path, [100, -100, 200, -200, 300])
    output_path = tmp_path / "short.json"

    compute_waveform(wav_path, output_path)

    payload = json.loads(output_path.read_text())
    assert len(payload["peaks"]) == 5
    assert payload["durationMs"] == round(5 / 16000 * 1000)


def test_waveform_empty_audio_produces_zero_peaks(tmp_path: Path) -> None:
    """A zero-sample WAV produces an empty peak list, not a crash."""
    wav_path = tmp_path / "empty.wav"
    _write_wav(wav_path, [])
    output_path = tmp_path / "empty.json"

    compute_waveform(wav_path, output_path)

    payload = json.loads(output_path.read_text())
    assert payload["peaks"] == []
    assert payload["durationMs"] == 0
