"""Shared backend test fixtures."""

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Return isolated test configuration."""
    return Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path / "data",
    )


@pytest.fixture
def make_sample_video() -> Callable[..., Path]:
    """Return a factory that renders a tiny, real video file with ffmpeg.

    Media is generated at test time (ffmpeg/ffprobe are on PATH in this
    environment) rather than checked in as binary fixtures, and kept
    small/short so the suite stays fast (part 14, Test Data).
    """

    def _make(
        path: Path,
        *,
        duration: float = 0.5,
        width: int = 64,
        height: int = 48,
        fps: int = 10,
        with_audio: bool = True,
    ) -> Path:
        command = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration={duration}:size={width}x{height}:rate={fps}",
        ]
        if with_audio:
            command += [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=1000:duration={duration}",
            ]
        command += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
        if with_audio:
            command += ["-c:a", "aac", "-shortest"]
        command += [str(path)]
        subprocess.run(command, check=True, capture_output=True, timeout=30)
        return path

    return _make
