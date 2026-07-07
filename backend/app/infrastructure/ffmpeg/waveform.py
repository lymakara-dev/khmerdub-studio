"""Waveform peak computation from an extracted WAV (ADR-0010, part 22).

Reads the just-extracted mono 16 kHz PCM WAV directly with the stdlib
``wave``/``array`` modules — no ``numpy``/``soundfile`` dependency
(ADR-0010) and no second FFmpeg decode (part 22: "single pass"). This
module is pure I/O: it knows only its two paths, never ``Settings`` or a
video id — the caller decides where the output JSON lives.
"""

import array
import json
import logging
import wave
from pathlib import Path

LOGGER = logging.getLogger(__name__)

#: Fixed bucket count for the peak grid (ADR-0010). Short clips with fewer
#: PCM samples than this produce fewer buckets instead of crashing or
#: padding — see ``compute_waveform``.
DEFAULT_BUCKET_COUNT = 1000

# ``extract_audio`` always produces 16-bit signed PCM (ffmpeg's default WAV
# codec, pcm_s16le); this is the only sample width this module supports.
_SUPPORTED_SAMPLE_WIDTH_BYTES = 2
_SIGNED_16BIT_TYPECODE = "h"


class WaveformComputationError(Exception):
    """Raised when waveform peaks cannot be computed from a WAV file.

    Carries only a short, generic ``reason`` — callers must never log the
    offending path itself (part 15: never log full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _read_mono_samples(wav_path: Path) -> tuple[array.array[int], int, int]:
    """Return (samples, sample_rate, duration_ms) for a mono 16-bit PCM WAV."""
    try:
        with wave.open(str(wav_path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            frame_count = wav_file.getnframes()
            raw = wav_file.readframes(frame_count)
    except (wave.Error, OSError) as exc:
        raise WaveformComputationError("could not read extracted audio") from exc

    if sample_width != _SUPPORTED_SAMPLE_WIDTH_BYTES:
        raise WaveformComputationError("unsupported PCM sample width")

    samples: array.array[int] = array.array(_SIGNED_16BIT_TYPECODE)
    usable_length = len(raw) - (len(raw) % samples.itemsize)
    samples.frombytes(raw[:usable_length])

    if channels > 1:
        # extract_audio always requests -ac 1, so this is a defensive
        # fallback for a WAV produced some other way: keep only the first
        # channel's samples rather than crash on an unexpected layout.
        samples = samples[::channels]

    duration_ms = int(round((frame_count / sample_rate) * 1000)) if sample_rate else 0
    return samples, sample_rate, duration_ms


def _compute_peaks(samples: array.array[int], bucket_count: int) -> list[list[int]]:
    """Compute min/max sample pairs over up to ``bucket_count`` buckets.

    Uses fewer buckets (one per sample) when the audio has fewer PCM
    samples than ``bucket_count`` — a very short clip degrades gracefully
    instead of crashing or padding with duplicate entries.
    """
    total_samples = len(samples)
    if total_samples == 0:
        return []

    effective_buckets = min(bucket_count, total_samples)
    peaks: list[list[int]] = []
    for index in range(effective_buckets):
        start = (index * total_samples) // effective_buckets
        end = ((index + 1) * total_samples) // effective_buckets
        end = max(end, start + 1)
        bucket = samples[start:end]
        peaks.append([min(bucket), max(bucket)])
    return peaks


def compute_waveform(
    wav_path: Path,
    output_path: Path,
    *,
    bucket_count: int = DEFAULT_BUCKET_COUNT,
) -> None:
    """Compute JSON peak data for ``wav_path`` and write it to ``output_path``.

    Writes ``{"sampleRate": int, "durationMs": int, "peaks": [[min, max],
    ...]}`` with exactly ``bucket_count`` peak pairs, or fewer if the audio
    has fewer PCM samples than that (ADR-0010). Raises
    :class:`WaveformComputationError` if the WAV cannot be read or uses an
    unsupported sample format.
    """
    samples, sample_rate, duration_ms = _read_mono_samples(wav_path)
    peaks = _compute_peaks(samples, bucket_count)

    payload = {
        "sampleRate": sample_rate,
        "durationMs": duration_ms,
        "peaks": peaks,
    }
    output_path.write_text(json.dumps(payload))
