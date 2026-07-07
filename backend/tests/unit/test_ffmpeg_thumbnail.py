"""Thumbnail-extraction wrapper tests against real, tiny sample media (ADR-0010)."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.thumbnail import (
    ThumbnailExtractionError,
    extract_thumbnail,
    select_thumbnail_timestamp_ms,
)


def test_select_thumbnail_timestamp_defaults_to_one_second() -> None:
    """A video of ordinary length is captured 1 second in (ADR-0010)."""
    assert select_thumbnail_timestamp_ms(90_000) == 1000


def test_select_thumbnail_timestamp_uses_midpoint_for_short_videos() -> None:
    """A video shorter than 2 seconds is captured at its midpoint (ADR-0010)."""
    assert select_thumbnail_timestamp_ms(500) == 250
    assert select_thumbnail_timestamp_ms(1999) == 999


def test_select_thumbnail_timestamp_handles_zero_duration() -> None:
    """A zero-duration video never yields a negative timestamp."""
    assert select_thumbnail_timestamp_ms(0) == 0


def test_extract_thumbnail_from_real_video(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A normal-length clip yields a real JPEG at the requested timestamp."""
    video = make_sample_video(tmp_path / "clip.mp4", duration=0.5)
    output = tmp_path / "thumbnail.jpg"

    extract_thumbnail(video, output, timestamp_ms=100)

    assert output.is_file()
    assert output.stat().st_size > 0
    with output.open("rb") as handle:
        assert handle.read(2) == b"\xff\xd8"  # JPEG magic bytes


def test_extract_thumbnail_short_clip_uses_midpoint_timestamp(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A clip under 2s captured at its computed midpoint still produces a frame."""
    duration_s = 0.5
    video = make_sample_video(tmp_path / "short.mp4", duration=duration_s)
    output = tmp_path / "thumbnail.jpg"
    timestamp_ms = select_thumbnail_timestamp_ms(int(duration_s * 1000))

    extract_thumbnail(video, output, timestamp_ms=timestamp_ms)

    assert output.is_file()
    assert output.stat().st_size > 0


def test_extract_thumbnail_corrupt_source_is_an_extraction_failure(
    tmp_path: Path,
) -> None:
    """Garbage bytes with a media extension fail extraction, not the process."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)
    output = tmp_path / "thumbnail.jpg"

    with pytest.raises(ThumbnailExtractionError):
        extract_thumbnail(corrupt, output, timestamp_ms=0)


def test_extract_thumbnail_timeout_is_reported_distinctly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subprocess timeout sets ``timed_out=True`` so callers can classify it."""
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"irrelevant")
    output = tmp_path / "thumbnail.jpg"

    def _raise_timeout(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=30)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    with pytest.raises(ThumbnailExtractionError) as exc_info:
        extract_thumbnail(video, output, timestamp_ms=0)

    assert exc_info.value.timed_out is True
