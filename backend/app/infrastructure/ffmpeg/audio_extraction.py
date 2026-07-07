"""FFmpeg audio-extraction subprocess wrapper (parts 09, 15, 22).

Mirrors ``probe.py``'s subprocess-safety conventions exactly: an explicit
argument list — never ``shell=True`` — an explicit timeout, and a
structured exception on any failure so a caller never has to catch a raw
``subprocess`` exception. This module is pure I/O: it knows only its two
paths, never ``Settings`` or a video id — the caller decides where the
output file lives.
"""

import logging
import subprocess
from pathlib import Path

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 60.0


class AudioExtractionError(Exception):
    """Raised when ffmpeg cannot extract audio from a source file.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths). ``timed_out``
    lets a caller distinguish a subprocess timeout (retryable, part 10) from
    every other failure (non-retryable invalid media).
    """

    def __init__(self, reason: str, *, timed_out: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.timed_out = timed_out


def extract_audio(
    source_path: Path,
    output_path: Path,
    *,
    timeout: float = _DEFAULT_TIMEOUT_SECONDS,
) -> None:
    """Extract mono 16 kHz WAV audio from ``source_path`` into ``output_path``.

    Runs ``ffmpeg -y -i <source_path> -vn -ac 1 -ar 16000 <output_path>``
    (part 22) via an argument-list subprocess invocation. Raises
    :class:`AudioExtractionError` on a non-zero exit, a timeout, or a
    missing ffmpeg executable — never lets a raw subprocess exception
    escape to the caller.
    """
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-i",
                str(source_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AudioExtractionError(
            "ffmpeg audio extraction timed out", timed_out=True
        ) from exc
    except OSError as exc:
        raise AudioExtractionError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise AudioExtractionError("ffmpeg exited with a non-zero status")
