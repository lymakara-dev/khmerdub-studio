"""FFmpeg dub-audio export subprocess wrapper (ADR-0018; parts 09, 22).

Extracts the dub audio track from the rendered MP4 (its first — and
only — audio stream, ADR-0016's render layout) into a standalone
deliverable: 16-bit PCM WAV at the dub track's 48 kHz sample rate, or
MP3 via ``libmp3lame``. This is distinct from ``audio_extraction.py``'s
ASR-preprocessing extract (mono 16 kHz): these files are user-facing
deliverables, so the dub track's channel layout and sample rate pass
through unchanged.

The subprocess timeout SCALES with the source's media duration (the
render wrapper's posture): PCM writing and MP3 encoding both run far
faster than real time, so the per-second factor is small, but a fixed
short timeout would fail legitimately long videos.

:func:`validate_audio_export` is the DoD's "All exports validated" half
for these files: ffprobe the output and require a readable container
with at least one audio stream. It returns a failure reason (or ``None``)
for the caller to act on rather than raising — an invalid output is a
validation outcome, not an I/O crash (the ``validate_render`` posture).

Mirrors the sibling wrappers' conventions exactly: argument-list
``subprocess.run``, never ``shell=True``, explicit timeout, structured
exception with a short generic reason, no user paths in messages. Pure
I/O: this module knows only its two paths and the source duration —
never ``Settings``, a video id, or a job id. ``output_path``'s parent
directory must already exist (the caller owns path management).
"""

import json
import logging
import subprocess
from pathlib import Path

from backend.app.infrastructure.ffmpeg.dub_mix import DUB_TRACK_SAMPLE_RATE

LOGGER = logging.getLogger(__name__)

# Extraction timeout scaling: a fixed floor for process startup plus
# half a wall-clock second per second of video — PCM/MP3 extraction is
# far faster than real time, so this stays generous while still
# bounding a hung subprocess.
_BASE_TIMEOUT_SECONDS = 60.0
_TIMEOUT_PER_MEDIA_SECOND = 0.5

_VALIDATE_TIMEOUT_SECONDS = 30.0

# libmp3lame VBR quality tier: -q:a 2 averages ~190 kbps — transparent
# for dubbed speech and the encoder documentation's recommended
# high-quality setting.
_MP3_VBR_QUALITY = "2"


class AudioExportError(Exception):
    """Raised when ffmpeg cannot extract a standalone audio deliverable.

    Carries only a short, generic ``reason`` — callers must never log
    the offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def default_audio_export_timeout(source_duration_ms: int) -> float:
    """Return an extraction timeout scaled to the source's duration."""
    return _BASE_TIMEOUT_SECONDS + max(source_duration_ms, 0) / 1000 * (
        _TIMEOUT_PER_MEDIA_SECOND
    )


def _run_audio_export(
    source_path: Path,
    output_path: Path,
    codec_arguments: list[str],
    timeout: float,
) -> None:
    """Run one ffmpeg audio-extraction invocation (shared WAV/MP3 core)."""
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(source_path),
                "-vn",
                "-map",
                "0:a:0",
                *codec_arguments,
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioExportError("ffmpeg audio export timed out") from exc
    except OSError as exc:
        raise AudioExportError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise AudioExportError("ffmpeg audio export exited with a non-zero status")


def export_wav_audio(
    source_path: Path,
    output_path: Path,
    *,
    source_duration_ms: int,
    timeout: float | None = None,
) -> None:
    """Extract the dub track as 16-bit PCM WAV at 48 kHz.

    ``timeout`` defaults to :func:`default_audio_export_timeout` of
    ``source_duration_ms``. Raises :class:`AudioExportError` on any
    failure — never lets a raw subprocess exception escape.
    """
    effective_timeout = (
        timeout
        if timeout is not None
        else default_audio_export_timeout(source_duration_ms)
    )
    _run_audio_export(
        source_path,
        output_path,
        ["-c:a", "pcm_s16le", "-ar", str(DUB_TRACK_SAMPLE_RATE)],
        effective_timeout,
    )
    LOGGER.info("dub audio exported as WAV")


def export_mp3_audio(
    source_path: Path,
    output_path: Path,
    *,
    source_duration_ms: int,
    timeout: float | None = None,
) -> None:
    """Extract the dub track as MP3 (``libmp3lame``, high-quality VBR).

    ``timeout`` defaults to :func:`default_audio_export_timeout` of
    ``source_duration_ms``. Raises :class:`AudioExportError` on any
    failure — never lets a raw subprocess exception escape.
    """
    effective_timeout = (
        timeout
        if timeout is not None
        else default_audio_export_timeout(source_duration_ms)
    )
    _run_audio_export(
        source_path,
        output_path,
        ["-c:a", "libmp3lame", "-q:a", _MP3_VBR_QUALITY],
        effective_timeout,
    )
    LOGGER.info("dub audio exported as MP3")


def validate_audio_export(
    output_path: Path,
    *,
    timeout: float = _VALIDATE_TIMEOUT_SECONDS,
) -> str | None:
    """Validate an exported audio file; a failure reason, or ``None``.

    Requires: the file exists, ffprobe can read the container, and at
    least one audio stream is present (``probe_media`` cannot serve
    here — it requires a video stream by design). Never raises — an
    unreadable output is reported as a reason string for the caller to
    act on (the ``validate_render`` posture).
    """
    if not output_path.is_file():
        return "output file is missing"

    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_streams",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "ffprobe timed out"
    except OSError:
        return "ffprobe could not be executed"

    if result.returncode != 0:
        return "ffprobe exited with a non-zero status"

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return "ffprobe produced unparseable output"
    streams = payload.get("streams") if isinstance(payload, dict) else None
    if not isinstance(streams, list):
        return "ffprobe output is missing stream data"
    has_audio_stream = any(
        isinstance(stream, dict) and stream.get("codec_type") == "audio"
        for stream in streams
    )
    if not has_audio_stream:
        return "no audio stream found"
    return None
