"""Final-render wrapper tests against real, tiny sample media (ADR-0016; parts 09, 22).

Renders real MP4s with real ffmpeg subprocess calls — the CPU path
always, the NVENC path when this machine's ``h264_nvenc`` probe encode
succeeds (skipped gracefully on CPU-only machines).
"""

import array
import math
import wave
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.encoder_detection import probe_h264_nvenc
from backend.app.infrastructure.ffmpeg.probe import probe_media
from backend.app.infrastructure.ffmpeg.render import (
    RENDER_DURATION_TOLERANCE_MS,
    VideoRenderError,
    default_render_timeout,
    render_video,
    validate_render,
)

_NVENC_AVAILABLE = probe_h264_nvenc()


def _write_dub_wav(path: Path, duration_ms: int) -> Path:
    """Write a mono 48 kHz 16-bit PCM sine-tone dub track."""
    sample_rate = 48000
    sample_count = int(sample_rate * duration_ms / 1000)
    samples = array.array(
        "h",
        (
            int(8000 * math.sin(2 * math.pi * 220 * index / sample_rate))
            for index in range(sample_count)
        ),
    )
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    return path


def test_render_produces_valid_mp4_with_video_and_audio(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """The libx264 path yields an ffprobe-valid MP4 carrying the dub audio."""
    source = make_sample_video(tmp_path / "source.mp4", duration=1.0)
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=1000)
    output = tmp_path / "rendered.mp4"

    render_video(
        source, dub, output, encoder="libx264", source_duration_ms=1000
    )

    probed = probe_media(output)
    assert probed.video_codec == "h264"
    assert probed.audio_codec == "aac"
    assert probed.audio_sample_rate == 48000
    validation = validate_render(output, source_duration_ms=1000)
    assert validation.valid is True
    assert validation.reason is None
    assert validation.duration_ms is not None


def test_render_preserves_source_resolution_and_frame_rate(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """No scaling this phase: width/height/fps pass through (ADR-0016)."""
    source = make_sample_video(
        tmp_path / "source.mp4", duration=1.0, width=128, height=96, fps=25
    )
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=1000)
    output = tmp_path / "rendered.mp4"

    render_video(
        source, dub, output, encoder="libx264", source_duration_ms=1000
    )

    probed = probe_media(output)
    assert (probed.width, probed.height) == (128, 96)
    assert probed.fps == pytest.approx(25, abs=0.5)


@pytest.mark.skipif(
    not _NVENC_AVAILABLE,
    reason="h264_nvenc probe encode failed on this machine",
)
def test_render_with_real_nvenc_encoder(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A real GPU encode also yields a valid MP4 (skipped without NVENC).

    NVENC rejects frames below a minimum dimension (~145x49), so this
    fixture is 256x144 — the same size the detection probe uses; the
    suite's default 64x48 fixture would fail the hardware encoder for
    a reason unrelated to the wrapper under test.
    """
    source = make_sample_video(
        tmp_path / "source.mp4", duration=1.0, width=256, height=144
    )
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=1000)
    output = tmp_path / "rendered.mp4"

    render_video(
        source, dub, output, encoder="h264_nvenc", source_duration_ms=1000
    )

    probed = probe_media(output)
    assert probed.video_codec == "h264"
    assert probed.audio_codec == "aac"
    assert validate_render(output, source_duration_ms=1000).valid is True


def test_render_missing_source_raises_structured_error(tmp_path: Path) -> None:
    """A nonexistent source video raises VideoRenderError, not a raw one."""
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=500)

    with pytest.raises(VideoRenderError):
        render_video(
            tmp_path / "missing.mp4",
            dub,
            tmp_path / "rendered.mp4",
            encoder="libx264",
            source_duration_ms=500,
        )


def test_render_unknown_preset_raises_structured_error(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """An unknown preset name surfaces as the wrapper's structured error."""
    source = make_sample_video(tmp_path / "source.mp4", duration=0.5)
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=500)

    with pytest.raises(VideoRenderError):
        render_video(
            source,
            dub,
            tmp_path / "rendered.mp4",
            encoder="libx264",
            preset="ultra",
            source_duration_ms=500,
        )


def test_validate_render_rejects_duration_outside_tolerance(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A duration off by more than +-1000 ms fails validation (ADR-0016)."""
    source = make_sample_video(tmp_path / "source.mp4", duration=1.0)
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=1000)
    output = tmp_path / "rendered.mp4"
    render_video(
        source, dub, output, encoder="libx264", source_duration_ms=1000
    )

    validation = validate_render(
        output, source_duration_ms=1000 + RENDER_DURATION_TOLERANCE_MS + 500
    )

    assert validation.valid is False
    assert validation.reason == "output duration outside tolerance"
    assert validation.duration_ms is not None


def test_validate_render_rejects_missing_file(tmp_path: Path) -> None:
    """A missing output file fails validation with a structured reason."""
    validation = validate_render(
        tmp_path / "missing.mp4", source_duration_ms=1000
    )

    assert validation.valid is False
    assert validation.reason == "output file is missing"
    assert validation.duration_ms is None


def test_validate_render_rejects_corrupt_file(tmp_path: Path) -> None:
    """Garbage bytes with an MP4 extension fail the readable-container check."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 40)

    validation = validate_render(corrupt, source_duration_ms=1000)

    assert validation.valid is False
    assert validation.reason is not None
    assert validation.duration_ms is None


def test_validate_render_rejects_output_without_audio_stream(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A video-only file fails the >=1-audio-stream requirement."""
    video_only = make_sample_video(
        tmp_path / "video_only.mp4", duration=1.0, with_audio=False
    )

    validation = validate_render(video_only, source_duration_ms=1000)

    assert validation.valid is False
    assert validation.reason == "no audio stream found"


def test_default_render_timeout_scales_with_video_duration() -> None:
    """Long videos get proportionally longer encode timeouts (ADR-0016)."""
    short = default_render_timeout(1_000)
    one_hour = default_render_timeout(3_600_000)

    assert short > 0
    assert one_hour > short
    # an hour of video gets at least an hour of encode budget
    assert one_hour >= 3_600
