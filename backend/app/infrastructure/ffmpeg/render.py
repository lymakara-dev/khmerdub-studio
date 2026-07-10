"""FFmpeg final-render subprocess wrapper (ADR-0016; parts 09, 22).

Re-encodes the source video with the mixed dub track as AAC 48 kHz into
an MP4 using the caller-selected encoder and quality preset. Source
resolution and frame rate are preserved (no scaling this phase —
ADR-0016; the future export-stage phase owns optional resolutions), and
the container is MP4 only. The subprocess timeout SCALES with the
video's duration (ADR-0016 Risks: long videos legitimately encode for
a long time — the sibling wrappers' short fixed timeouts must not be
reused here).

:func:`validate_render` implements the rendering spec's "Reject invalid
outputs": ffprobe the output and require a readable container, at least
one video and one audio stream, and a duration within ±1000 ms of the
source video's (ADR-0016). It returns a structured result for the
caller (the WP-2 worker) to act on rather than raising — an invalid
output is a validation outcome, not an I/O crash.

Mirrors the sibling wrappers' conventions exactly: argument-list
``subprocess.run``, never ``shell=True``, explicit timeout, structured
exception with a short generic reason, no user paths in messages. Pure
I/O: this module knows only paths, the encoder/preset names, and the
source duration — never ``Settings``, a video id, or a job id.
``output_path``'s parent directory must already exist (the caller owns
path management).
"""

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from backend.app.infrastructure.ffmpeg.dub_mix import DUB_TRACK_SAMPLE_RATE
from backend.app.infrastructure.ffmpeg.probe import MediaProbeError, probe_media
from backend.app.infrastructure.ffmpeg.render_presets import (
    DEFAULT_RENDER_PRESET,
    encoder_arguments,
)

LOGGER = logging.getLogger(__name__)

#: Output duration must be within this of the source's (ADR-0016).
RENDER_DURATION_TOLERANCE_MS: Final[int] = 1000

# Encode timeout scaling: a fixed floor for process startup and short
# clips, plus four wall-clock seconds per second of video — generous
# even for a worst-case libx264 fallback on the target hardware
# (NVENC is faster than real time per the rendering spec's own
# performance target).
_BASE_TIMEOUT_SECONDS = 120.0
_TIMEOUT_PER_MEDIA_SECOND = 4.0

_VALIDATE_TIMEOUT_SECONDS = 30.0


class VideoRenderError(Exception):
    """Raised when the final MP4 cannot be encoded.

    Carries only a short, generic ``reason`` — callers must never log
    the offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class RenderValidation:
    """Structured outcome of :func:`validate_render` (rendering spec).

    ``valid`` is the caller's decision bit; ``reason`` names the first
    failed check (``None`` when valid); ``duration_ms`` is the probed
    output duration when the container was readable, else ``None``.
    """

    valid: bool
    reason: str | None
    duration_ms: int | None


def default_render_timeout(source_duration_ms: int) -> float:
    """Return an encode timeout scaled to the source video's duration."""
    return _BASE_TIMEOUT_SECONDS + max(source_duration_ms, 0) / 1000 * (
        _TIMEOUT_PER_MEDIA_SECOND
    )


def render_video(
    source_path: Path,
    dub_audio_path: Path,
    output_path: Path,
    *,
    encoder: str,
    source_duration_ms: int,
    preset: str = DEFAULT_RENDER_PRESET,
    timeout: float | None = None,
) -> None:
    """Encode ``source_path``'s video with ``dub_audio_path`` into an MP4.

    Maps the source's first video stream and the dub track's audio,
    encoding video with ``encoder`` at ``preset``'s quality tier and
    audio as AAC 48 kHz; resolution and frame rate pass through
    unchanged. ``timeout`` defaults to
    :func:`default_render_timeout` of ``source_duration_ms``.

    Raises :class:`VideoRenderError` for an unknown encoder/preset, a
    non-zero ffmpeg exit, a timeout, or a missing ffmpeg executable —
    never lets a raw subprocess exception escape to the caller.
    """
    try:
        preset_arguments = encoder_arguments(encoder, preset)
    except ValueError as exc:
        raise VideoRenderError("unknown encoder or preset") from exc

    effective_timeout = (
        timeout
        if timeout is not None
        else default_render_timeout(source_duration_ms)
    )

    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(source_path),
                "-i",
                str(dub_audio_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                encoder,
                *preset_arguments,
                "-c:a",
                "aac",
                "-ar",
                str(DUB_TRACK_SAMPLE_RATE),
                "-movflags",
                "+faststart",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoRenderError("ffmpeg render timed out") from exc
    except OSError as exc:
        raise VideoRenderError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise VideoRenderError("ffmpeg render exited with a non-zero status")

    LOGGER.info("video rendered: encoder=%s preset=%s", encoder, preset)


def validate_render(
    output_path: Path,
    source_duration_ms: int,
    *,
    timeout: float = _VALIDATE_TIMEOUT_SECONDS,
) -> RenderValidation:
    """Validate a rendered MP4 against the rendering spec's checklist.

    Requires: the file exists, ffprobe can read the container and finds
    at least one video stream (``probe_media`` enforces both), at least
    one audio stream, and a duration within
    :data:`RENDER_DURATION_TOLERANCE_MS` of ``source_duration_ms``.
    Never raises — an unreadable or out-of-tolerance output is reported
    as an invalid :class:`RenderValidation` for the caller to act on.
    """
    if not output_path.is_file():
        return RenderValidation(
            valid=False, reason="output file is missing", duration_ms=None
        )

    try:
        probed = probe_media(output_path, timeout=timeout)
    except MediaProbeError as exc:
        return RenderValidation(valid=False, reason=exc.reason, duration_ms=None)

    if probed.audio_codec is None:
        return RenderValidation(
            valid=False,
            reason="no audio stream found",
            duration_ms=probed.duration_ms,
        )

    duration_delta_ms = abs(probed.duration_ms - source_duration_ms)
    if duration_delta_ms > RENDER_DURATION_TOLERANCE_MS:
        return RenderValidation(
            valid=False,
            reason="output duration outside tolerance",
            duration_ms=probed.duration_ms,
        )

    return RenderValidation(valid=True, reason=None, duration_ms=probed.duration_ms)
