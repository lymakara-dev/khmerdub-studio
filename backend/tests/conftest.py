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


@pytest.fixture(autouse=True)
def _isolated_process_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isolate every test's ``get_settings().data_directory`` under ``tmp_path``.

    Phase 8 (ADR-0010) introduces code that calls the process-wide cached
    ``get_settings()`` directly (``application.commands.video``,
    ``workers.extract_audio_worker``, and — Phase 13 WP-2 — ``workers.
    tts_worker``) to generate real files, per the lead's instruction to
    "read the directory from get_settings()" rather than threading a
    ``Settings`` object through. Without this fixture, every test in the
    suite would share the one process-wide ``Settings()`` that
    ``get_settings()`` caches on first call (``data_directory`` defaulting
    to the literal ``backend/data`` under the repo root) — writing real
    generated files into the actual repository tree and leaking state
    between tests. A test file that already builds its own ``Settings``
    (for its database engine, say) and monkeypatches these same names to
    that object simply overrides this default with an equivalent one; they
    never conflict since both ultimately anchor to the same per-test
    ``tmp_path``.
    """
    isolated_settings = Settings(data_directory=tmp_path / "data")
    monkeypatch.setattr(
        "backend.app.application.commands.video.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.workers.extract_audio_worker.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.workers.tts_worker.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.workers.audio_alignment_worker.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.workers.rendering_worker.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.workers.export_worker.get_settings",
        lambda: isolated_settings,
    )
    monkeypatch.setattr(
        "backend.app.application.commands.media.get_settings",
        lambda: isolated_settings,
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
