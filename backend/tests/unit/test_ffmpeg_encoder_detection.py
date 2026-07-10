"""Encoder-detection tests (ADR-0016; parts 09, 22).

The real ``h264_nvenc`` probe runs against the actual ffmpeg binary; the
fallback and caching paths monkeypatch ONLY the probe (never ffmpeg
generally), per the WP-1 test brief.
"""

import subprocess
from collections.abc import Iterator

import pytest

from backend.app.infrastructure.ffmpeg import encoder_detection
from backend.app.infrastructure.ffmpeg.encoder_detection import (
    FALLBACK_VIDEO_ENCODER,
    PREFERRED_VIDEO_ENCODER,
    detect_video_encoder,
    probe_h264_nvenc,
    reset_video_encoder_cache,
)


@pytest.fixture(autouse=True)
def _clean_cache() -> Iterator[None]:
    """Isolate every test from the process-wide detection cache."""
    reset_video_encoder_cache()
    yield
    reset_video_encoder_cache()


def test_detection_returns_a_supported_encoder() -> None:
    """The real probe always resolves to one of the ADR-0016 pair."""
    encoder = detect_video_encoder()

    assert encoder in {PREFERRED_VIDEO_ENCODER, FALLBACK_VIDEO_ENCODER}


def test_probe_failure_falls_back_to_libx264(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed nvenc probe selects the CPU fallback, without raising."""
    monkeypatch.setattr(
        encoder_detection, "probe_h264_nvenc", lambda *, timeout: False
    )

    assert detect_video_encoder() == FALLBACK_VIDEO_ENCODER


def test_probe_success_selects_nvenc(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful nvenc probe selects the hardware encoder."""
    monkeypatch.setattr(
        encoder_detection, "probe_h264_nvenc", lambda *, timeout: True
    )

    assert detect_video_encoder() == PREFERRED_VIDEO_ENCODER


def test_detection_result_is_cached_per_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The probe runs exactly once; later calls reuse the cached answer."""
    calls: list[float] = []

    def _probe(*, timeout: float) -> bool:
        calls.append(timeout)
        return True

    monkeypatch.setattr(encoder_detection, "probe_h264_nvenc", _probe)

    first = detect_video_encoder()
    second = detect_video_encoder()

    assert first == second == PREFERRED_VIDEO_ENCODER
    assert len(calls) == 1


def test_reset_forces_a_fresh_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resetting the cache makes the next call probe again."""
    calls: list[float] = []

    def _probe(*, timeout: float) -> bool:
        calls.append(timeout)
        return False

    monkeypatch.setattr(encoder_detection, "probe_h264_nvenc", _probe)

    detect_video_encoder()
    reset_video_encoder_cache()
    detect_video_encoder()

    assert len(calls) == 2


def test_probe_missing_binary_reports_unusable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing ffmpeg executable means "not usable", never an exception."""

    def _raise_missing(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)

    assert probe_h264_nvenc() is False


def test_probe_timeout_reports_unusable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hung probe encode means "not usable", never an exception."""

    def _raise_timeout(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=30)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)

    assert probe_h264_nvenc() is False
