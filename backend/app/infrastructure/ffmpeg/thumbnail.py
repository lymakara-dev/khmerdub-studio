"""FFmpeg thumbnail-extraction subprocess wrapper (ADR-0010, parts 09, 15, 22).

Mirrors ``probe.py``'s subprocess-safety conventions exactly: an explicit
argument list — never ``shell=True`` — an explicit timeout, and a
structured exception on any failure. This module is pure I/O: it knows
only its paths and an explicit timestamp, never ``Settings`` or a video
id — the caller decides where the output file lives and what duration
the source video has.
"""

import logging
import subprocess
from pathlib import Path

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 30.0
_MAX_WIDTH_PX = 320

#: Below this source duration, the thumbnail is captured at the midpoint
#: instead of the fixed 1-second mark, to dodge black/fade-in first frames
#: on very short clips (ADR-0010).
_SHORT_VIDEO_THRESHOLD_MS = 2000
_DEFAULT_TIMESTAMP_MS = 1000


class ThumbnailExtractionError(Exception):
    """Raised when ffmpeg cannot capture a thumbnail frame from a source file.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths). ``timed_out``
    lets a caller distinguish a subprocess timeout from every other failure.
    """

    def __init__(self, reason: str, *, timed_out: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.timed_out = timed_out


def select_thumbnail_timestamp_ms(duration_ms: int) -> int:
    """Return the capture timestamp for a video of the given duration.

    1 second in by default, or the midpoint for videos shorter than 2
    seconds (ADR-0010) — computed from an already-known duration so no
    extra probe is needed.
    """
    if duration_ms < _SHORT_VIDEO_THRESHOLD_MS:
        return max(duration_ms // 2, 0)
    return _DEFAULT_TIMESTAMP_MS


def extract_thumbnail(
    source_path: Path,
    output_path: Path,
    *,
    timestamp_ms: int,
    timeout: float = _DEFAULT_TIMEOUT_SECONDS,
) -> None:
    """Capture a single representative JPEG frame from ``source_path``.

    Runs ``ffmpeg -y -ss <timestamp> -i <source_path> -frames:v 1 -vf
    scale=320:-1 -q:v 2 <output_path>`` (part 22), scaled to a max width of
    320px preserving aspect ratio. Raises :class:`ThumbnailExtractionError`
    on a non-zero exit, a timeout, or a missing ffmpeg executable.
    """
    timestamp_seconds = max(timestamp_ms, 0) / 1000.0
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{timestamp_seconds:.3f}",
                "-i",
                str(source_path),
                "-frames:v",
                "1",
                "-vf",
                f"scale={_MAX_WIDTH_PX}:-1",
                "-q:v",
                "2",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ThumbnailExtractionError(
            "ffmpeg thumbnail extraction timed out", timed_out=True
        ) from exc
    except OSError as exc:
        raise ThumbnailExtractionError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise ThumbnailExtractionError("ffmpeg exited with a non-zero status")
