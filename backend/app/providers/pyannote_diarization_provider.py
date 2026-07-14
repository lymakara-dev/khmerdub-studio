"""Local Pyannote speaker diarization with graceful fallback (ADR-0012).

Wraps ``pyannote.audio.Pipeline``'s pretrained
``pyannote/speaker-diarization-3.1`` pipeline behind the
``DiarizationProvider`` contract, mirroring ``FasterWhisperProvider``'s
lazy-load shape exactly (ADR-0011/ADR-0012): lock-guarded, idempotent
``initialize()``, ``asyncio.to_thread`` bridging, an injectable pipeline
factory so the test suite never touches a real model, network, or GPU.

Gender estimation (``estimate_gender``) is independent of the pipeline —
it reads PCM samples directly from the WAV file (stdlib ``wave``,
mirroring ``waveform.py``'s technique) and runs a simple
autocorrelation-based F0 (pitch) heuristic with ``numpy``, per ADR-0012.

Hugging Face token handling: when no token is configured,
:meth:`PyannoteDiarizationProvider.initialize` raises
:class:`~backend.app.providers.exceptions.DiarizationUnavailableError`
immediately, without ever calling the pipeline factory (cheap-fail: no
wasted network attempt). When a token is present but pipeline
construction or inference fails for any reason (bad token, license not
accepted, network error, incompatible environment, pyannote/torch
import failure, ...), the failure is also wrapped in
``DiarizationUnavailableError`` — never a raw exception, since an engine
error message could otherwise embed text mentioning the token. The
token itself is never logged or included in any exception reason.
"""

import asyncio
import importlib.metadata
import logging
import time
import wave
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Protocol

import numpy as np

from backend.app.providers.base import ProviderHealth, ProviderStatus
from backend.app.providers.diarization import (
    DiarizationProvider,
    DiarizationTurn,
    Gender,
    GenderEstimate,
)
from backend.app.providers.exceptions import DiarizationUnavailableError

LOGGER = logging.getLogger(__name__)

_PIPELINE_ID = "pyannote/speaker-diarization-3.1"

# F0 heuristic constants (ADR-0012): a documented-simple baseline, not a
# trained classifier. Validated against synthetic 110 Hz / 220 Hz test
# tones (see ``test_pyannote_diarization_provider.py``).
_FRAME_MS = 40
"""Analysis frame length: long enough to hold several periods of a
human-voice-range F0 (>= ~2.5 periods even at the 100 Hz floor)."""

_HOP_MS = 20
"""50% frame overlap — enough temporal resolution without excessive
recomputation for a short per-speaker voiced range."""

_MIN_F0_HZ = 60.0
"""Below the lowest plausible human voice fundamental; bounds the
autocorrelation lag search to avoid picking sub-harmonics."""

_MAX_F0_HZ = 400.0
"""Above the highest plausible human voice fundamental; bounds the
autocorrelation lag search to avoid picking harmonics."""

_MIN_FRAME_RMS = 50.0
"""Frames quieter than this (out of a 16-bit PCM range) are treated as
silence/noise and skipped before pitch picking — chosen well below a
normal speech frame's RMS but well above digital silence/dither noise."""

_MIN_NORMALIZED_AUTOCORR_PEAK = 0.3
"""A frame's best autocorrelation peak must reach 30% of its zero-lag
energy to be trusted as periodic (voiced) rather than noise-like."""

_MIN_VOICED_FRAMES = 5
"""Fewer voiced frames than this across all of a speaker's
``voiced_ranges`` is treated as insufficient signal -> ``Gender.UNKNOWN``
(e.g. silence, or ranges too short to contain this many frames)."""

_MALE_FEMALE_THRESHOLD_HZ = 165.0
"""The conventional male/female mean-F0 crossover (ADR-0012)."""


class DiarizationSegmentLike(Protocol):
    """The slice of pyannote's ``Segment`` the provider reads."""

    start: float
    end: float


class AnnotationLike(Protocol):
    """The slice of pyannote's ``Annotation`` the provider reads."""

    def itertracks(
        self, *, yield_label: bool
    ) -> Iterable[tuple[DiarizationSegmentLike, object, str]]:
        """Iterate ``(segment, track, speaker_label)`` triples."""
        ...


class PipelineLike(Protocol):
    """The one-call surface of ``pyannote.audio.Pipeline`` we use."""

    def __call__(self, audio_path: str) -> AnnotationLike:
        """Run diarization on ``audio_path``, returning an annotation."""
        ...


PipelineFactory = Callable[[str], PipelineLike]
"""Builds the pretrained pipeline from a Hugging Face token.

Only ever called with a non-``None`` token — :meth:`initialize` raises
before calling this when no token is configured.
"""


def _default_pipeline_factory(token: str) -> PipelineLike:
    """Construct the real ``Pipeline`` (lazy import: untyped package).

    ``pyannote.audio`` ships no ``py.typed`` marker, so it is imported
    lazily here and covered by a mypy override in ``pyproject.toml`` —
    the identical pattern ``faster_whisper_provider.py`` established.
    """
    from pyannote.audio import Pipeline

    pipeline = Pipeline.from_pretrained(_PIPELINE_ID, token=token)
    if pipeline is None:
        raise RuntimeError(f"pyannote.audio returned no pipeline for {_PIPELINE_ID!r}")
    return pipeline


def _read_pcm_samples(audio_path: Path) -> tuple[np.ndarray, int]:
    """Read mono float64 PCM samples and the sample rate from a WAV.

    Mirrors ``waveform.py``'s stdlib ``wave`` technique. Raises
    ``wave.Error``/``OSError`` on unreadable audio and ``ValueError`` on
    an unsupported sample width — deliberately *not* wrapped in
    :class:`DiarizationUnavailableError`, since that exception's only
    meaning elsewhere in this module is "diarization pipeline
    unavailable, fall back to one speaker." A gender-estimation read
    failure is a different, per-speaker concern that the WP-2 stage
    worker catches broadly and degrades to ``estimated_gender=None``
    (ADR-0012), never triggering the single-speaker fallback.
    """
    with wave.open(str(audio_path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()
        raw = wav_file.readframes(frame_count)

    if sample_width != 2:
        raise ValueError("unsupported PCM sample width")

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float64)
    if channels > 1:
        samples = samples[::channels]
    return samples, sample_rate


def _iter_frames(
    samples: np.ndarray, sample_rate: int, frame_ms: int, hop_ms: int
) -> Iterator[np.ndarray]:
    """Yield overlapping fixed-length frames; yields nothing if ``samples``
    is shorter than one frame."""
    frame_len = max(1, int(sample_rate * frame_ms / 1000))
    hop_len = max(1, int(sample_rate * hop_ms / 1000))
    last_start = samples.size - frame_len
    for start in range(0, last_start + 1, hop_len):
        yield samples[start : start + frame_len]


def _frame_rms(frame: np.ndarray) -> float:
    """The frame's root-mean-square amplitude (a cheap energy/silence gate)."""
    return float(np.sqrt(np.mean(np.square(frame))))


def _estimate_frame_f0(frame: np.ndarray, sample_rate: int) -> float | None:
    """Autocorrelation-based F0 estimate for one frame, or ``None``.

    ``None`` means the frame's strongest periodicity peak (within the
    ``_MIN_F0_HZ``.._MAX_F0_HZ`` lag search range) was too weak relative
    to the frame's zero-lag energy to trust as voiced pitch.
    """
    centered = frame - frame.mean()
    autocorr_full = np.correlate(centered, centered, mode="full")
    zero_lag_index = centered.size - 1
    autocorr = autocorr_full[zero_lag_index:]

    zero_lag_energy = autocorr[0]
    if zero_lag_energy <= 0:
        return None

    min_lag = max(1, int(sample_rate / _MAX_F0_HZ))
    max_lag = min(int(sample_rate / _MIN_F0_HZ), autocorr.size - 1)
    if min_lag > max_lag:
        return None

    search_window = autocorr[min_lag : max_lag + 1]
    peak_lag = min_lag + int(np.argmax(search_window))

    normalized_peak = autocorr[peak_lag] / zero_lag_energy
    if normalized_peak < _MIN_NORMALIZED_AUTOCORR_PEAK:
        return None

    return sample_rate / peak_lag


class PyannoteDiarizationProvider(DiarizationProvider):
    """Speaker diarization via Pyannote, with pitch-based gender estimation.

    See the module docstring for the graceful-fallback contract and the
    F0 heuristic's documented thresholds.
    """

    id = "pyannote"
    name = "Pyannote"

    def __init__(
        self,
        huggingface_token: str | None,
        *,
        pipeline_factory: PipelineFactory = _default_pipeline_factory,
    ) -> None:
        """Store configuration; the pipeline itself is loaded lazily."""
        self._huggingface_token = huggingface_token
        self._pipeline_factory = pipeline_factory
        self._pipeline: PipelineLike | None = None
        self._init_lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Load the pipeline if not loaded yet (idempotent, part 18).

        Raises :class:`DiarizationUnavailableError` immediately, without
        calling the pipeline factory, when no token is configured
        (ADR-0012: cheap-fail, no wasted network attempt). Wraps any
        pipeline-construction failure in the same exception.
        """
        if self._pipeline is not None:
            return
        async with self._init_lock:
            if self._pipeline is not None:
                return
            token = self._huggingface_token
            if token is None:
                raise DiarizationUnavailableError(
                    "no Hugging Face token configured"
                )
            self._pipeline = await asyncio.to_thread(self._load_pipeline, token)
        LOGGER.info("Diarization pipeline loaded: model=%s", _PIPELINE_ID)

    async def health_check(self) -> ProviderHealth:
        """Report status without touching the pipeline (part 18: no state change)."""
        try:
            version = importlib.metadata.version("pyannote.audio")
        except importlib.metadata.PackageNotFoundError:
            version = "unknown"
        return ProviderHealth(
            status=ProviderStatus.OK,
            version=version,
            model=_PIPELINE_ID,
            model_loaded=self._pipeline is not None,
        )

    async def detect_speakers(self, audio_path: Path) -> tuple[DiarizationTurn, ...]:
        """Diarize ``audio_path`` (ADR-0012).

        Loads the pipeline on first call. Both load failures and
        inference failures surface uniformly as
        :class:`DiarizationUnavailableError` — ADR-0012's simplest safe
        posture: any failure at any point falls back to one speaker, so
        the stage worker does not need to distinguish "never loaded"
        from "loaded but failed at inference."
        """
        await self.initialize()
        pipeline = self._pipeline
        if pipeline is None:  # defensive: initialize() either set it or raised
            raise DiarizationUnavailableError("diarization pipeline is not loaded")
        started = time.perf_counter()
        turns = await asyncio.to_thread(self._run_diarization, pipeline, audio_path)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        LOGGER.info(
            "Diarization completed: turns=%d duration_ms=%d",
            len(turns),
            elapsed_ms,
        )
        return turns

    async def estimate_gender(
        self,
        audio_path: Path,
        voiced_ranges: tuple[tuple[int, int], ...],
    ) -> GenderEstimate:
        """Estimate gender from ``voiced_ranges`` via an F0 heuristic.

        Independent of the pipeline — does not require
        :meth:`initialize` and never raises
        :class:`DiarizationUnavailableError`. A WAV read failure
        propagates as ``OSError``/``wave.Error``/``ValueError``, which
        the WP-2 stage worker catches per-speaker and degrades to
        ``estimated_gender=None`` (ADR-0012) rather than failing the
        stage.
        """
        return await asyncio.to_thread(
            self._estimate_gender_sync, audio_path, voiced_ranges
        )

    async def shutdown(self) -> None:
        """Drop the loaded pipeline so its memory can be reclaimed."""
        async with self._init_lock:
            was_loaded = self._pipeline is not None
            self._pipeline = None
        if was_loaded:
            LOGGER.info("Diarization pipeline released: model=%s", _PIPELINE_ID)

    def _load_pipeline(self, token: str) -> PipelineLike:
        """Build the pipeline, wrapping any failure (ADR-0012)."""
        try:
            return self._pipeline_factory(token)
        except Exception as error:
            raise DiarizationUnavailableError(
                "diarization pipeline could not be loaded"
            ) from error

    def _run_diarization(
        self, pipeline: PipelineLike, audio_path: Path
    ) -> tuple[DiarizationTurn, ...]:
        """Run the blocking inference call and shape the ordered result."""
        try:
            annotation = pipeline(str(audio_path))
            tracks = list(annotation.itertracks(yield_label=True))
        except Exception as error:
            raise DiarizationUnavailableError(
                "diarization inference failed"
            ) from error

        turns = [
            DiarizationTurn(
                speaker_label=label,
                start_ms=int(round(segment.start * 1000)),
                end_ms=int(round(segment.end * 1000)),
            )
            for segment, _track, label in tracks
        ]
        turns.sort(key=lambda turn: (turn.start_ms, turn.end_ms))
        return tuple(turns)

    def _estimate_gender_sync(
        self,
        audio_path: Path,
        voiced_ranges: tuple[tuple[int, int], ...],
    ) -> GenderEstimate:
        """Slice ``voiced_ranges`` from the WAV and run the F0 heuristic."""
        samples, sample_rate = _read_pcm_samples(audio_path)

        f0_values: list[float] = []
        frames_examined = 0
        for start_ms, end_ms in voiced_ranges:
            start_index = max(0, int(sample_rate * start_ms / 1000))
            end_index = max(start_index, int(sample_rate * end_ms / 1000))
            range_samples = samples[start_index:end_index]
            for frame in _iter_frames(range_samples, sample_rate, _FRAME_MS, _HOP_MS):
                frames_examined += 1
                if _frame_rms(frame) < _MIN_FRAME_RMS:
                    continue
                f0 = _estimate_frame_f0(frame, sample_rate)
                if f0 is not None:
                    f0_values.append(f0)

        if len(f0_values) < _MIN_VOICED_FRAMES:
            return GenderEstimate(gender=Gender.UNKNOWN, confidence=None)

        mean_f0 = sum(f0_values) / len(f0_values)
        gender = (
            Gender.MALE if mean_f0 < _MALE_FEMALE_THRESHOLD_HZ else Gender.FEMALE
        )
        confidence = len(f0_values) / frames_examined if frames_examined else None
        LOGGER.info(
            "Gender estimated: gender=%s mean_f0_hz=%.1f voiced_frames=%d/%d",
            gender,
            mean_f0,
            len(f0_values),
            frames_examined,
        )
        return GenderEstimate(gender=gender, confidence=confidence)
