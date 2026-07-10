"""Remux wrapper tests against real, tiny sample media (ADR-0018; parts 09, 22)."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.probe import probe_media
from backend.app.infrastructure.ffmpeg.remux import (
    RemuxError,
    default_remux_timeout,
    remux_media,
)


def test_remux_mp4_to_mkv_copies_both_streams(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """An MP4 remuxed to MKV keeps its codecs — a copy, not a re-encode."""
    source = make_sample_video(tmp_path / "source.mp4", duration=0.5)
    output = tmp_path / "output.mkv"

    remux_media(source, output, source_duration_ms=500)

    probed = probe_media(output)
    assert "matroska" in probed.container
    assert probed.video_codec == "h264"
    assert probed.audio_codec == "aac"


def test_remux_mp4_to_mov_copies_both_streams(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """An MP4 remuxed to MOV keeps its codecs — a copy, not a re-encode."""
    source = make_sample_video(tmp_path / "source.mp4", duration=0.5)
    output = tmp_path / "output.mov"

    remux_media(source, output, source_duration_ms=500)

    probed = probe_media(output)
    assert probed.video_codec == "h264"
    assert probed.audio_codec == "aac"


def test_remux_missing_source_raises_structured_error(tmp_path: Path) -> None:
    """A nonexistent source raises RemuxError, not a raw subprocess error."""
    with pytest.raises(RemuxError):
        remux_media(
            tmp_path / "missing.mp4",
            tmp_path / "output.mkv",
            source_duration_ms=500,
        )


def test_remux_corrupt_source_is_a_remux_failure(tmp_path: Path) -> None:
    """Garbage bytes with a media extension fail the remux, not the process."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)

    with pytest.raises(RemuxError):
        remux_media(corrupt, tmp_path / "output.mkv", source_duration_ms=500)


def test_remux_timeout_raises_structured_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subprocess timeout surfaces as the wrapper's structured error."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")

    def _raise_timeout(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=60)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    with pytest.raises(RemuxError):
        remux_media(source, tmp_path / "output.mkv", source_duration_ms=500)


def test_remux_missing_binary_is_a_remux_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing ffmpeg executable is reported as a remux failure."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")

    def _raise_missing(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)

    with pytest.raises(RemuxError):
        remux_media(source, tmp_path / "output.mkv", source_duration_ms=500)


def test_default_remux_timeout_scales_with_media_duration() -> None:
    """Long videos get proportionally longer remux timeouts."""
    short = default_remux_timeout(1_000)
    one_hour = default_remux_timeout(3_600_000)

    assert short > 0
    assert one_hour > short
