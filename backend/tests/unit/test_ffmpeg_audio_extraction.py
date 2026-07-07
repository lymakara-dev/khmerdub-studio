"""Audio-extraction wrapper tests against real, tiny sample media (parts 09, 22)."""

import subprocess
import wave
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.audio_extraction import (
    AudioExtractionError,
    extract_audio,
)


def test_extract_audio_from_video_with_audio_track(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A video with an audio track produces a mono 16 kHz WAV."""
    video = make_sample_video(tmp_path / "clip.mp4", duration=0.5, with_audio=True)
    output = tmp_path / "audio.wav"

    extract_audio(video, output)

    assert output.is_file()
    with wave.open(str(output), "rb") as wav_file:
        assert wav_file.getnchannels() == 1
        assert wav_file.getframerate() == 16000
        assert wav_file.getnframes() > 0


def test_extract_audio_from_video_without_audio_track_fails(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """ffmpeg has no audio stream to map, so extraction fails cleanly."""
    video = make_sample_video(tmp_path / "silent.mp4", duration=0.5, with_audio=False)
    output = tmp_path / "audio.wav"

    with pytest.raises(AudioExtractionError) as exc_info:
        extract_audio(video, output)

    assert exc_info.value.timed_out is False


def test_extract_audio_corrupt_source_is_an_extraction_failure(
    tmp_path: Path,
) -> None:
    """Garbage bytes with a media extension fail extraction, not the process."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)
    output = tmp_path / "audio.wav"

    with pytest.raises(AudioExtractionError):
        extract_audio(corrupt, output)


def test_extract_audio_timeout_is_reported_distinctly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subprocess timeout sets ``timed_out=True`` so callers can classify it."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")
    output = tmp_path / "audio.wav"

    def _raise_timeout(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=60)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    with pytest.raises(AudioExtractionError) as exc_info:
        extract_audio(video, output)

    assert exc_info.value.timed_out is True


def test_extract_audio_missing_binary_is_an_extraction_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing ffmpeg executable is reported as an extraction failure."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")
    output = tmp_path / "audio.wav"

    def _raise_missing(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)

    with pytest.raises(AudioExtractionError) as exc_info:
        extract_audio(video, output)

    assert exc_info.value.timed_out is False
