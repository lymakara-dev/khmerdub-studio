"""FFmpeg stream-copy remux subprocess wrapper (ADR-0018; parts 09, 22).

Rewraps the rendered MP4 into another container (MOV/MKV) with
``-c copy`` — the user-export path never re-encodes (ADR-0018: rendering
owns encode parameters; remux keeps export fast and deterministic). The
target container is inferred by ffmpeg from ``output_path``'s extension,
so the caller names the output file for the container it wants.

The subprocess timeout SCALES with the source's media duration (the
render wrapper's posture): a remux is disk-bound, not encode-bound, so
the per-second factor is small — but a long video is also a large file,
and a fixed short timeout would fail legitimate exports.

Mirrors the sibling wrappers' conventions exactly: argument-list
``subprocess.run``, never ``shell=True``, explicit timeout, structured
exception with a short generic reason, no user paths in messages. Pure
I/O: this module knows only its two paths and the source duration —
never ``Settings``, a video id, or a job id. ``output_path``'s parent
directory must already exist (the caller owns path management).
"""

import logging
import subprocess
from pathlib import Path

LOGGER = logging.getLogger(__name__)

# Remux timeout scaling: a fixed floor for process startup plus half a
# wall-clock second per second of video — a stream copy moves bytes at
# disk speed, so this stays generous even for very large files while
# still bounding a hung subprocess.
_BASE_TIMEOUT_SECONDS = 60.0
_TIMEOUT_PER_MEDIA_SECOND = 0.5


class RemuxError(Exception):
    """Raised when ffmpeg cannot rewrap a source file's streams.

    Carries only a short, generic ``reason`` — callers must never log
    the offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def default_remux_timeout(source_duration_ms: int) -> float:
    """Return a remux timeout scaled to the source video's duration."""
    return _BASE_TIMEOUT_SECONDS + max(source_duration_ms, 0) / 1000 * (
        _TIMEOUT_PER_MEDIA_SECOND
    )


def remux_media(
    source_path: Path,
    output_path: Path,
    *,
    source_duration_ms: int,
    timeout: float | None = None,
) -> None:
    """Rewrap ``source_path``'s streams into ``output_path``'s container.

    Runs ``ffmpeg -y -i <source_path> -map 0 -c copy <output_path>``:
    every stream is copied bit-for-bit, never re-encoded, into the
    container named by ``output_path``'s extension. ``timeout`` defaults
    to :func:`default_remux_timeout` of ``source_duration_ms``.

    Raises :class:`RemuxError` on a non-zero exit (ADR-0018 Risks:
    exotic codec/container combinations legitimately refuse a stream
    copy), a timeout, or a missing ffmpeg executable — never lets a raw
    subprocess exception escape to the caller.
    """
    effective_timeout = (
        timeout if timeout is not None else default_remux_timeout(source_duration_ms)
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
                "-map",
                "0",
                "-c",
                "copy",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RemuxError("ffmpeg remux timed out") from exc
    except OSError as exc:
        raise RemuxError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise RemuxError("ffmpeg remux exited with a non-zero status")

    LOGGER.info("media remuxed: container=%s", output_path.suffix.lstrip("."))
