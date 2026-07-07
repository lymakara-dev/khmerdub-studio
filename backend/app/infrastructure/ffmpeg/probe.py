"""FFprobe subprocess wrapper (parts 09, 15, 22).

Invokes ``ffprobe`` as a subprocess with an explicit argument list —
never ``shell=True`` — so a crafted path can never be interpreted as a
shell command (part 15, Command Injection). Any failure to analyze the
file (non-zero exit, timeout, unparseable output, missing video stream)
raises :class:`MediaProbeError`; it is always a validation outcome for
the caller to handle, never an unhandled exception.
"""

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 30.0
_UNPARSEABLE_ERRORS = (KeyError, TypeError, ValueError, AttributeError, IndexError)


class MediaProbeError(Exception):
    """Raised when ffprobe cannot produce usable metadata for a file.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class ProbedMedia:
    """Media metadata parsed from an ffprobe report (parts 09, 22)."""

    container: str
    duration_ms: int
    fps: float
    width: int
    height: int
    bitrate: int | None
    video_codec: str
    audio_codec: str | None
    audio_channels: int | None
    audio_sample_rate: int | None
    rotation: int


def _run_ffprobe(path: Path, timeout: float) -> str:
    """Invoke ffprobe against ``path`` and return its raw JSON stdout."""
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError("ffprobe timed out") from exc
    except OSError as exc:
        raise MediaProbeError("ffprobe could not be executed") from exc

    if result.returncode != 0:
        raise MediaProbeError("ffprobe exited with a non-zero status")
    return result.stdout


def _as_mapping(value: object) -> dict[str, Any] | None:
    """Narrow an arbitrary JSON value to a string-keyed mapping, if it is one."""
    return value if isinstance(value, dict) else None


def _as_str(value: object) -> str | None:
    """Narrow an arbitrary JSON value to a string, if it is one."""
    return value if isinstance(value, str) else None


def _parse_int(value: object) -> int | None:
    """Best-effort coercion of a JSON scalar to ``int``, or ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            try:
                return int(float(value))
            except ValueError:
                return None
    return None


def _parse_float(value: object) -> float | None:
    """Best-effort coercion of a JSON scalar to ``float``, or ``None``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _parse_fraction(value: object) -> float:
    """Parse an ffprobe ``"num/den"`` frame-rate string into a float."""
    text = _as_str(value)
    if not text:
        return 0.0
    numerator_text, separator, denominator_text = text.partition("/")
    try:
        numerator = float(numerator_text)
        denominator = float(denominator_text) if separator else 1.0
    except ValueError:
        return 0.0
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _extract_rotation(stream: dict[str, Any]) -> int:
    """Read stream rotation from tags or display-matrix side data, default 0."""
    tags = _as_mapping(stream.get("tags")) or {}
    rotate_tag = _parse_int(tags.get("rotate"))
    if rotate_tag is not None:
        return rotate_tag

    side_data_entries = stream.get("side_data_list")
    if isinstance(side_data_entries, list):
        for entry in side_data_entries:
            mapping = _as_mapping(entry)
            if mapping is None:
                continue
            rotation = _parse_int(mapping.get("rotation"))
            if rotation is not None:
                return rotation
    return 0


def _select_stream(
    streams: list[Any], codec_type: str
) -> dict[str, Any] | None:
    """Return the first stream of the given codec type, if present."""
    for entry in streams:
        mapping = _as_mapping(entry)
        if mapping is not None and mapping.get("codec_type") == codec_type:
            return mapping
    return None


def probe_media(
    path: Path, *, timeout: float = _DEFAULT_TIMEOUT_SECONDS
) -> ProbedMedia:
    """Analyze a media file with ffprobe and return its parsed metadata.

    Extracts container, duration, fps, width/height, bitrate, video
    codec, audio codec/channels/sample rate, and rotation (parts 09,
    22). Any failure to do so — non-zero/timeout exit, unparseable
    output, or a file with no usable video stream — raises
    :class:`MediaProbeError`.
    """
    stdout = _run_ffprobe(path, timeout)

    try:
        payload = json.loads(stdout)
        fmt = _as_mapping(payload.get("format"))
        streams = payload.get("streams")
        if fmt is None or not isinstance(streams, list):
            raise MediaProbeError("ffprobe output is missing format/stream data")

        video_stream = _select_stream(streams, "video")
        if video_stream is None:
            raise MediaProbeError("no video stream found")
        audio_stream = _select_stream(streams, "audio")

        width = _parse_int(video_stream.get("width"))
        height = _parse_int(video_stream.get("height"))
        if width is None or height is None:
            raise MediaProbeError("video stream is missing dimensions")

        video_codec = _as_str(video_stream.get("codec_name"))
        if not video_codec:
            raise MediaProbeError("video stream is missing a codec name")

        duration_raw = fmt.get("duration")
        if duration_raw is None:
            duration_raw = video_stream.get("duration")
        duration_seconds = _parse_float(duration_raw)
        if duration_seconds is None:
            raise MediaProbeError("media duration could not be determined")
        duration_ms = int(round(duration_seconds * 1000))

        fps = _parse_fraction(
            video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        )
        bitrate = _parse_int(fmt.get("bit_rate"))
        container = _as_str(fmt.get("format_name")) or "unknown"

        audio_codec = _as_str(audio_stream.get("codec_name")) if audio_stream else None
        audio_channels = (
            _parse_int(audio_stream.get("channels")) if audio_stream else None
        )
        audio_sample_rate = (
            _parse_int(audio_stream.get("sample_rate")) if audio_stream else None
        )
        rotation = _extract_rotation(video_stream)
    except json.JSONDecodeError as exc:
        raise MediaProbeError("ffprobe produced unparseable output") from exc
    except MediaProbeError:
        raise
    except _UNPARSEABLE_ERRORS as exc:
        raise MediaProbeError("ffprobe output could not be interpreted") from exc

    return ProbedMedia(
        container=container,
        duration_ms=duration_ms,
        fps=fps,
        width=width,
        height=height,
        bitrate=bitrate,
        video_codec=video_codec,
        audio_codec=audio_codec,
        audio_channels=audio_channels,
        audio_sample_rate=audio_sample_rate,
        rotation=rotation,
    )
