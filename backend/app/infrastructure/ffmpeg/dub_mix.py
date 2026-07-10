"""FFmpeg dub-track mixing subprocess wrapper (ADR-0016; parts 07, 09, 22).

Assembles the Khmer dub track from per-segment WAV files: a silent
``anullsrc`` base lasting the video's ``duration_ms``, each segment's
WAV placed at its ``start_ms`` via ``adelay``, mixed with ``amix``
(input normalization DISABLED so amix's default per-input attenuation
doesn't quiet segments — ADR-0016), then ``loudnorm`` to the spec's
-16 LUFS, producing one 48 kHz mono WAV (part 07: "48 kHz retained for
final rendering"). Overlapping segments simply mix, and a segment
overflowing past the video's end extends the track (``amix``
``duration=longest``) — nothing is ever truncated (ADR-0016, matching
Phase 15's never-truncate posture).

The filter graph is written to a file and passed via
``-filter_complex_script``, never on the command line — long
transcripts would otherwise exceed argv limits (ADR-0016 Risks). Per
the rendering spec's cleanup policy the script file is removed on
success and preserved on failure for diagnostics.

Mirrors the sibling wrappers' conventions exactly: argument-list
``subprocess.run``, never ``shell=True``, explicit timeout, structured
exception with a short generic reason, no user paths in messages. Pure
I/O: this module knows only paths, offsets, and durations — never
``Settings``, a video id, or a segment id. ``output_path``'s parent
directory must already exist (the caller owns path management,
mirroring ``wav_writer.write_wav``).
"""

import logging
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

LOGGER = logging.getLogger(__name__)

#: The dub track's output sample rate (part 07: 48 kHz for rendering).
DUB_TRACK_SAMPLE_RATE: Final[int] = 48000

#: The spec's loudness target (rendering spec: -16 LUFS).
LOUDNESS_TARGET_LUFS: Final[float] = -16.0

_LOUDNESS_TRUE_PEAK_DB = -1.5
_LOUDNESS_RANGE_LU = 11.0

# Audio-only filtering runs far faster than real time; the base covers
# process startup and the per-second factor covers very long tracks.
_BASE_TIMEOUT_SECONDS = 60.0
_TIMEOUT_PER_MEDIA_SECOND = 0.5


class DubMixError(Exception):
    """Raised when the dub track cannot be mixed.

    Carries only a short, generic ``reason`` — callers must never log
    the offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class DubSegment:
    """One segment's synthesized (and aligned) WAV and its placement."""

    wav_path: Path
    start_ms: int


def default_mix_timeout(duration_ms: int) -> float:
    """Return a subprocess timeout scaled to the track's duration."""
    return _BASE_TIMEOUT_SECONDS + max(duration_ms, 0) / 1000 * (
        _TIMEOUT_PER_MEDIA_SECOND
    )


def _build_filter_graph(segments: Sequence[DubSegment], duration_ms: int) -> str:
    """Render the adelay/amix/loudnorm filter graph as script text."""
    lines = [
        f"anullsrc=r={DUB_TRACK_SAMPLE_RATE}:cl=mono:d={duration_ms / 1000:.3f}"
        "[base];"
    ]
    for index, segment in enumerate(segments):
        lines.append(
            f"[{index}:a]aresample={DUB_TRACK_SAMPLE_RATE},"
            f"adelay={segment.start_ms}:all=1[seg{index}];"
        )
    mix_inputs = "[base]" + "".join(f"[seg{i}]" for i in range(len(segments)))
    lines.append(
        f"{mix_inputs}amix=inputs={len(segments) + 1}:duration=longest:"
        "normalize=0[mixed];"
    )
    lines.append(
        f"[mixed]loudnorm=I={LOUDNESS_TARGET_LUFS}:TP={_LOUDNESS_TRUE_PEAK_DB}:"
        f"LRA={_LOUDNESS_RANGE_LU},aresample={DUB_TRACK_SAMPLE_RATE}[dub]"
    )
    return "\n".join(lines) + "\n"


def mix_dub_track(
    segments: Sequence[DubSegment],
    output_path: Path,
    duration_ms: int,
    *,
    timeout: float | None = None,
) -> None:
    """Mix ``segments`` into one 48 kHz mono dub WAV at ``output_path``.

    ``duration_ms`` is the video's duration: the silent base guarantees
    the track lasts at least that long even with sparse segments, while
    a segment overflowing past it extends the track rather than being
    truncated. ``timeout`` defaults to :func:`default_mix_timeout`.

    Raises :class:`DubMixError` when there are no segments, a segment
    placement is invalid, the duration is not positive, or the ffmpeg
    subprocess fails/times out/cannot be executed.
    """
    if not segments:
        raise DubMixError("no segments to mix")
    if duration_ms <= 0:
        raise DubMixError("track duration must be positive")
    if any(segment.start_ms < 0 for segment in segments):
        raise DubMixError("segment start offset is negative")

    effective_timeout = (
        timeout if timeout is not None else default_mix_timeout(duration_ms)
    )

    script_path = output_path.parent / f"{output_path.stem}.filter_complex"
    script_path.write_text(_build_filter_graph(segments, duration_ms))

    command = ["ffmpeg", "-y", "-loglevel", "error"]
    for segment in segments:
        command += ["-i", str(segment.wav_path)]
    command += [
        "-filter_complex_script",
        str(script_path),
        "-map",
        "[dub]",
        "-c:a",
        "pcm_s16le",
        "-ar",
        str(DUB_TRACK_SAMPLE_RATE),
        str(output_path),
    ]

    # The script file is removed only on success; on any failure it is
    # preserved for diagnostics (rendering spec, Temporary Files).
    try:
        result = subprocess.run(  # noqa: S603 - argument list, never shell=True
            command,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DubMixError("ffmpeg dub mix timed out") from exc
    except OSError as exc:
        raise DubMixError("ffmpeg could not be executed") from exc

    if result.returncode != 0:
        raise DubMixError("ffmpeg dub mix exited with a non-zero status")

    script_path.unlink(missing_ok=True)
    LOGGER.info(
        "dub track mixed: %d segment(s) over %d ms", len(segments), duration_ms
    )
