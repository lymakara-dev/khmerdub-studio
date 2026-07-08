"""FFmpeg/FFprobe adapters (part 05, 09, 22)."""

from backend.app.infrastructure.ffmpeg.audio_extraction import (
    AudioExtractionError,
    extract_audio,
)
from backend.app.infrastructure.ffmpeg.probe import (
    MediaProbeError,
    ProbedMedia,
    probe_media,
)
from backend.app.infrastructure.ffmpeg.thumbnail import (
    ThumbnailExtractionError,
    extract_thumbnail,
    select_thumbnail_timestamp_ms,
)
from backend.app.infrastructure.ffmpeg.wav_writer import write_wav
from backend.app.infrastructure.ffmpeg.waveform import (
    WaveformComputationError,
    compute_waveform,
)

__all__ = [
    "AudioExtractionError",
    "MediaProbeError",
    "ProbedMedia",
    "ThumbnailExtractionError",
    "WaveformComputationError",
    "compute_waveform",
    "extract_audio",
    "extract_thumbnail",
    "probe_media",
    "select_thumbnail_timestamp_ms",
    "write_wav",
]
