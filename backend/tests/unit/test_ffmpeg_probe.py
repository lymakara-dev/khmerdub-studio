"""FFprobe wrapper tests against real, tiny sample media (parts 09, 15, 22)."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.probe import MediaProbeError, probe_media


def test_probe_valid_video_with_audio(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A valid file with audio yields fully parsed metadata."""
    video = make_sample_video(tmp_path / "clip.mp4", duration=0.5, with_audio=True)

    media = probe_media(video)

    assert media.width == 64
    assert media.height == 48
    assert media.video_codec == "h264"
    assert 200 <= media.duration_ms <= 1500
    assert media.fps > 0
    assert media.audio_codec == "aac"
    assert media.audio_channels == 1
    assert media.audio_sample_rate == 44100
    assert media.rotation == 0
    assert "mp4" in media.container or "mov" in media.container


def test_probe_video_without_audio(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A video-only file leaves the audio fields unset, not crashed."""
    video = make_sample_video(
        tmp_path / "silent.mp4", duration=0.5, with_audio=False
    )

    media = probe_media(video)

    assert media.audio_codec is None
    assert media.audio_channels is None
    assert media.audio_sample_rate is None


def test_probe_corrupt_file_is_a_validation_failure(tmp_path: Path) -> None:
    """Garbage bytes with a media extension fail probing, not the process."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)

    with pytest.raises(MediaProbeError):
        probe_media(corrupt)


def test_probe_truncated_file_is_a_validation_failure(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A real file truncated mid-stream fails probing cleanly."""
    video = make_sample_video(tmp_path / "clip.mp4", duration=0.5)
    original = video.read_bytes()
    truncated = tmp_path / "truncated.mp4"
    truncated.write_bytes(original[: max(1, len(original) // 10)])

    with pytest.raises(MediaProbeError):
        probe_media(truncated)


def test_probe_empty_file_is_a_validation_failure(tmp_path: Path) -> None:
    """A zero-byte file fails probing rather than crashing."""
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")

    with pytest.raises(MediaProbeError):
        probe_media(empty)


def test_probe_timeout_is_a_validation_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ffprobe call that exceeds the timeout is a validation failure."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")

    def _raise_timeout(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="ffprobe", timeout=30)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    with pytest.raises(MediaProbeError):
        probe_media(video)


def test_probe_missing_binary_is_a_validation_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing ffprobe executable is reported as a validation failure."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")

    def _raise_missing(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("ffprobe not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)

    with pytest.raises(MediaProbeError):
        probe_media(video)


def test_probe_unparseable_json_is_a_validation_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Non-JSON ffprobe stdout is a validation failure, not a crash."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")

    def _fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout="not json", stderr=""
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)

    with pytest.raises(MediaProbeError):
        probe_media(video)


def test_probe_missing_video_stream_is_a_validation_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Media with no video stream (e.g., an audio-only file) is rejected."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")

    def _fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=["ffprobe"],
            returncode=0,
            stdout='{"format": {}, "streams": []}',
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", _fake_run)

    with pytest.raises(MediaProbeError):
        probe_media(video)
