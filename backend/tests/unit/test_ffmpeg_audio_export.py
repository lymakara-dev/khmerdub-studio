"""Dub-audio export wrapper tests against real media (ADR-0018; parts 09, 22)."""

import json
import subprocess
import wave
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.app.infrastructure.ffmpeg.audio_export import (
    AudioExportError,
    default_audio_export_timeout,
    export_mp3_audio,
    export_wav_audio,
    validate_audio_export,
)


def _probe_audio_codec(path: Path) -> str:
    """Return the first audio stream's codec name via real ffprobe."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    streams = json.loads(result.stdout)["streams"]
    codecs = [
        stream["codec_name"]
        for stream in streams
        if stream["codec_type"] == "audio"
    ]
    assert codecs, "expected at least one audio stream"
    return str(codecs[0])


def test_export_wav_audio_produces_48k_pcm(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """The WAV deliverable is 16-bit PCM at 48 kHz and validates."""
    source = make_sample_video(tmp_path / "rendered.mp4", duration=0.5)
    output = tmp_path / "audio.wav"

    export_wav_audio(source, output, source_duration_ms=500)

    with wave.open(str(output), "rb") as wav_file:
        assert wav_file.getframerate() == 48000
        assert wav_file.getsampwidth() == 2
        assert wav_file.getnframes() > 0
    assert validate_audio_export(output) is None


def test_export_mp3_audio_produces_mp3(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """The MP3 deliverable carries a real MP3 audio stream and validates."""
    source = make_sample_video(tmp_path / "rendered.mp4", duration=0.5)
    output = tmp_path / "audio.mp3"

    export_mp3_audio(source, output, source_duration_ms=500)

    assert output.stat().st_size > 0
    assert _probe_audio_codec(output) == "mp3"
    assert validate_audio_export(output) is None


def test_export_audio_without_audio_track_fails(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """ffmpeg has no audio stream to map, so extraction fails cleanly."""
    source = make_sample_video(
        tmp_path / "silent.mp4", duration=0.5, with_audio=False
    )

    with pytest.raises(AudioExportError):
        export_wav_audio(source, tmp_path / "audio.wav", source_duration_ms=500)


def test_export_audio_corrupt_source_is_an_export_failure(tmp_path: Path) -> None:
    """Garbage bytes with a media extension fail extraction, not the process."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)

    with pytest.raises(AudioExportError):
        export_mp3_audio(corrupt, tmp_path / "audio.mp3", source_duration_ms=500)


def test_export_audio_missing_binary_is_an_export_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing ffmpeg executable is reported as an export failure."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")

    def _raise_missing(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("ffmpeg not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)

    with pytest.raises(AudioExportError):
        export_wav_audio(source, tmp_path / "audio.wav", source_duration_ms=500)


def test_validate_audio_export_rejects_missing_file(tmp_path: Path) -> None:
    """A missing output file fails validation with a structured reason."""
    assert validate_audio_export(tmp_path / "missing.wav") == (
        "output file is missing"
    )


def test_validate_audio_export_rejects_corrupt_file(tmp_path: Path) -> None:
    """Garbage bytes with an audio extension fail the readable check."""
    corrupt = tmp_path / "corrupt.wav"
    corrupt.write_bytes(b"not-real-audio" * 40)

    assert validate_audio_export(corrupt) is not None


def test_validate_audio_export_rejects_file_without_audio_stream(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A readable file with no audio stream fails the stream check."""
    video_only = make_sample_video(
        tmp_path / "video_only.mp4", duration=0.5, with_audio=False
    )

    assert validate_audio_export(video_only) == "no audio stream found"


def test_default_audio_export_timeout_scales_with_media_duration() -> None:
    """Long videos get proportionally longer extraction timeouts."""
    short = default_audio_export_timeout(1_000)
    one_hour = default_audio_export_timeout(3_600_000)

    assert short > 0
    assert one_hour > short
