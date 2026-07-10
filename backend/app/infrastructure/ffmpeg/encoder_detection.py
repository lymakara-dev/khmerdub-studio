"""Runtime video-encoder detection (ADR-0016; parts 09, 22).

Detects whether ``h264_nvenc`` is genuinely usable by running a tiny
real test encode — an encoder listed by ``ffmpeg -encoders`` can still
fail at runtime without a usable driver (ADR-0016) — and falls back to
``libx264`` on any probe failure, so a missing/broken GPU degrades to a
slower CPU encode rather than an error. The result is cached per
process (ADR-0016: "detected at first use, cached per process"); the
deliberate module-level cache is resettable via
:func:`reset_video_encoder_cache` for tests and diagnostics.

Mirrors the sibling wrappers' subprocess conventions (argument list,
never ``shell=True``, explicit timeout) but never raises: detection is
a selection step, not a validation outcome — there is always an answer
(``libx264`` exists in every ffmpeg build this project supports; a
completely missing ffmpeg binary surfaces later as the render step's
structured error, exactly as it would have anyway).
"""

import logging
import subprocess
from typing import Final

LOGGER = logging.getLogger(__name__)

#: The preferred hardware encoder and its CPU fallback (ADR-0016).
PREFERRED_VIDEO_ENCODER: Final[str] = "h264_nvenc"
FALLBACK_VIDEO_ENCODER: Final[str] = "libx264"

_DEFAULT_PROBE_TIMEOUT_SECONDS = 30.0

# NVENC rejects very small frames ("Frame Dimension less than the
# minimum supported value" below roughly 145x49, verified directly in
# this environment), so the probe uses a small-but-valid 256x144 frame.
_PROBE_SOURCE = "testsrc=duration=0.2:size=256x144:rate=10"

_cached_encoder: str | None = None


def probe_h264_nvenc(*, timeout: float = _DEFAULT_PROBE_TIMEOUT_SECONDS) -> bool:
    """Return whether a tiny real ``h264_nvenc`` test encode succeeds.

    Encodes two lavfi test frames to the null muxer — no files touched.
    Any failure (non-zero exit, timeout, missing ffmpeg binary) means
    "not usable"; this function never raises.
    """
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                _PROBE_SOURCE,
                "-frames:v",
                "2",
                "-pix_fmt",
                "yuv420p",
                "-c:v",
                PREFERRED_VIDEO_ENCODER,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    return result.returncode == 0


def detect_video_encoder(
    *, timeout: float = _DEFAULT_PROBE_TIMEOUT_SECONDS
) -> str:
    """Return the video encoder to use: ``h264_nvenc`` or ``libx264``.

    Probes ``h264_nvenc`` with a real test encode on first call and
    caches the answer for the rest of the process (ADR-0016). Logs the
    selection (rendering spec: record the encoder).
    """
    global _cached_encoder
    if _cached_encoder is None:
        nvenc_usable = probe_h264_nvenc(timeout=timeout)
        _cached_encoder = (
            PREFERRED_VIDEO_ENCODER if nvenc_usable else FALLBACK_VIDEO_ENCODER
        )
        LOGGER.info(
            "video encoder detected: %s (h264_nvenc probe %s)",
            _cached_encoder,
            "succeeded" if nvenc_usable else "failed",
        )
    return _cached_encoder


def reset_video_encoder_cache() -> None:
    """Clear the cached detection result so the next call re-probes."""
    global _cached_encoder
    _cached_encoder = None
