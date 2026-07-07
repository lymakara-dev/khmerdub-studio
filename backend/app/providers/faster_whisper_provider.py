"""Local Faster-Whisper speech provider (parts 08, 18, 23; ADR-0011).

Wraps ``faster_whisper.WhisperModel`` behind the ``SpeechProvider``
contract. The model is loaded lazily on first use (faster-whisper's
built-in Hugging Face hub fetch downloads it on first run) inside
``asyncio.to_thread`` — model load and transcription are blocking
CPU/GPU work and must never stall the scheduler's event loop.

Testability (ADR-0011): the constructor takes an injectable
``model_factory`` typed against a small :class:`WhisperModelLike`
protocol, so the entire test suite runs with a fake model — no network,
no model download, no GPU. faster-whisper 1.2.1 ships no ``py.typed``
marker, so the real class is imported lazily inside the default factory
and covered by a mypy override in ``pyproject.toml``.
"""

import asyncio
import importlib.metadata
import json
import logging
import math
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol

from backend.app.providers.base import ProviderHealth, ProviderStatus
from backend.app.providers.exceptions import ModelUnavailableError, TranscriptionError
from backend.app.providers.speech import (
    SpeechProvider,
    TranscriptionResult,
    TranscriptionSegment,
)

LOGGER = logging.getLogger(__name__)

_CUDA_CAPABLE_DEVICES = frozenset({"auto", "cuda"})


class TranscribedSegmentLike(Protocol):
    """The slice of faster-whisper's ``Segment`` the provider reads."""

    start: float
    end: float
    text: str
    avg_logprob: float


class TranscriptionInfoLike(Protocol):
    """The slice of faster-whisper's ``TranscriptionInfo`` the provider reads."""

    language: str
    language_probability: float


class WhisperModelLike(Protocol):
    """The one-method surface of ``faster_whisper.WhisperModel`` we use."""

    def transcribe(
        self, audio: str, *, vad_filter: bool
    ) -> tuple[Iterable[TranscribedSegmentLike], TranscriptionInfoLike]:
        """Transcribe ``audio``, returning a segment iterator and run info."""
        ...


ModelFactory = Callable[[str, str, str], WhisperModelLike]
"""Builds a model from ``(model_name, device, compute_type)``."""


def _default_model_factory(
    model_name: str, device: str, compute_type: str
) -> WhisperModelLike:
    """Construct the real ``WhisperModel`` (lazy import: untyped package)."""
    from faster_whisper import WhisperModel

    model: WhisperModelLike = WhisperModel(
        model_name, device=device, compute_type=compute_type
    )
    return model


def _confidence_from_avg_logprob(avg_logprob: float) -> float:
    """Map a segment's ``avg_logprob`` to a 0..1 confidence.

    ``avg_logprob`` is the mean per-token log-probability, so ``exp`` of
    it is the geometric-mean token probability — a natural 0..1
    confidence. Clamped to 1.0 defensively (log-probabilities should
    never be positive).
    """
    return min(1.0, math.exp(avg_logprob))


class FasterWhisperProvider(SpeechProvider):
    """Local Whisper transcription via faster-whisper (ADR-0011).

    Device resolution: when ``device`` is ``auto`` or ``cuda`` and model
    construction fails (missing cuDNN, unsupported GPU), the provider
    retries once on CPU with a logged warning — a slow transcription
    beats a dead pipeline (ADR-0011). Only when CPU also fails does it
    raise :class:`ModelUnavailableError`.
    """

    id = "faster-whisper"
    name = "Faster-Whisper"

    def __init__(
        self,
        model_name: str,
        device: str,
        compute_type: str,
        *,
        model_factory: ModelFactory = _default_model_factory,
    ) -> None:
        """Store configuration; the model itself is loaded lazily."""
        self._model_name = model_name
        self._device = device
        self._compute_type = compute_type
        self._model_factory = model_factory
        self._model: WhisperModelLike | None = None
        self._resolved_device: str | None = None
        self._init_lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Load the model if it is not loaded yet (idempotent, part 18).

        Raises :class:`ModelUnavailableError` when the model cannot be
        downloaded or constructed on any usable device.
        """
        if self._model is not None:
            return
        async with self._init_lock:
            if self._model is not None:
                return
            self._model = await asyncio.to_thread(self._load_model)
        LOGGER.info(
            "Speech model loaded: model=%s device=%s compute_type=%s",
            self._model_name,
            self._resolved_device,
            self._compute_type,
        )

    async def health_check(self) -> ProviderHealth:
        """Report status without touching the model (part 18: no state change)."""
        try:
            version = importlib.metadata.version("faster-whisper")
        except importlib.metadata.PackageNotFoundError:
            version = "unknown"
        return ProviderHealth(
            status=ProviderStatus.OK,
            version=version,
            model=self._model_name,
            model_loaded=self._model is not None,
        )

    async def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Transcribe ``audio_path`` with built-in VAD (ADR-0011).

        Loads the model on first call. Any engine failure during
        transcription raises :class:`TranscriptionError`; a model-load
        failure propagates as :class:`ModelUnavailableError`.
        """
        await self.initialize()
        model = self._model
        if model is None:  # defensive: initialize() either set it or raised
            raise ModelUnavailableError("speech model is not loaded")
        started = time.perf_counter()
        result = await asyncio.to_thread(self._run_transcription, model, audio_path)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        LOGGER.info(
            "Transcription completed: model=%s device=%s segments=%d "
            "language=%s duration_ms=%d",
            self._model_name,
            self._resolved_device,
            len(result.segments),
            result.language,
            elapsed_ms,
        )
        return result

    async def shutdown(self) -> None:
        """Drop the loaded model so its memory can be reclaimed."""
        async with self._init_lock:
            was_loaded = self._model is not None
            self._model = None
            self._resolved_device = None
        if was_loaded:
            LOGGER.info("Speech model released: model=%s", self._model_name)

    def _load_model(self) -> WhisperModelLike:
        """Build the model, falling back from CUDA to CPU (ADR-0011)."""
        try:
            model = self._model_factory(
                self._model_name, self._device, self._compute_type
            )
        except Exception as error:
            if self._device not in _CUDA_CAPABLE_DEVICES:
                raise ModelUnavailableError(
                    "speech model could not be loaded"
                ) from error
            LOGGER.warning(
                "Model load failed on device=%s; falling back to cpu (model=%s)",
                self._device,
                self._model_name,
            )
            try:
                model = self._model_factory(self._model_name, "cpu", self._compute_type)
            except Exception as cpu_error:
                raise ModelUnavailableError(
                    "speech model could not be loaded"
                ) from cpu_error
            self._resolved_device = "cpu"
            return model
        self._resolved_device = self._device
        return model

    def _run_transcription(
        self, model: WhisperModelLike, audio_path: Path
    ) -> TranscriptionResult:
        """Run the blocking transcription and shape the typed result.

        Materializing faster-whisper's lazy segment generator *is* the
        transcription work, so it happens here, inside the thread bridge.
        """
        try:
            segments_iterable, info = model.transcribe(
                str(audio_path), vad_filter=True
            )
            materialized = list(segments_iterable)
            language = info.language
            language_probability = info.language_probability
        except Exception as error:
            raise TranscriptionError("speech transcription failed") from error

        segments = tuple(
            TranscriptionSegment(
                start_ms=int(round(segment.start * 1000)),
                end_ms=int(round(segment.end * 1000)),
                text=segment.text.strip(),
                confidence=_confidence_from_avg_logprob(segment.avg_logprob),
            )
            for segment in materialized
        )
        raw_json = json.dumps(
            {
                "language": language,
                "language_probability": language_probability,
                "segments": [
                    {
                        "start": segment.start,
                        "end": segment.end,
                        "text": segment.text,
                        "avg_logprob": segment.avg_logprob,
                    }
                    for segment in materialized
                ],
            }
        )
        return TranscriptionResult(
            language=language,
            language_confidence=language_probability,
            segments=segments,
            raw_json=raw_json,
        )
