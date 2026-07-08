"""Local Khmer text-to-speech via Meta's MMS VITS model (ADR-0015).

Wraps ``transformers.VitsModel``/``transformers.AutoTokenizer`` loaded
from ``facebook/mms-tts-khm`` behind the ``TTSProvider`` contract,
mirroring ``FasterWhisperProvider``'s/``PyannoteDiarizationProvider``'s
lazy-load shape exactly (ADR-0011/ADR-0012/ADR-0015): a lock-guarded,
idempotent ``initialize()``, ``asyncio.to_thread`` bridging for all
blocking model-load and inference work, and an injectable model factory
so the test suite never touches a real ~145 MB checkpoint, network, or
GPU (part 08: "Testability through mocks").

Typing note: unlike ``faster-whisper``/``pyannote.audio``,
``transformers==4.57.6`` *does* ship a ``py.typed`` marker, so no mypy
override entry is needed for it here. The small ``VitsModelLike``/
``TokenizerLike`` protocols below exist for a different reason than
``faster_whisper_provider.py``'s: dependency-injection/testability
(ADR-0011's pattern), isolating the injectable factory's parameter
types from the concrete, heavyweight ``transformers`` classes rather
than working around missing types.

Device resolution: unlike faster-whisper (which accepts a literal
``"auto"`` device string natively), plain PyTorch ``.to(device)`` has no
such concept. ``"auto"``/``"cuda"`` both resolve to a first attempt on
``"cuda"``, falling back to ``"cpu"`` on failure with a logged warning
— the same CUDA→CPU fallback posture ADR-0011 established, adapted to
torch's stricter device vocabulary.

Synthesis note: the tokenizer's ``BatchEncoding`` is unpacked
explicitly by key (``input_ids``) rather than via ``**inputs``, since
MMS-TTS synthesizes one un-padded sequence at a time (no batching, per
ADR-0015) — any ``attention_mask`` the tokenizer might also return
carries no information beyond ``input_ids``'s own shape in that case.
"""

import asyncio
import importlib.metadata
import logging
import time
from collections.abc import Callable
from typing import Protocol

from backend.app.providers.base import ProviderHealth, ProviderStatus
from backend.app.providers.exceptions import TtsUnavailableError
from backend.app.providers.tts import SynthesizedAudio, TTSProvider

LOGGER = logging.getLogger(__name__)

_CUDA_CAPABLE_DEVICES = frozenset({"auto", "cuda"})

#: ``facebook/mms-tts-khm``'s fixed ``sampling_rate`` (verified via the
#: model's Hugging Face config, ADR-0015) — not configurable, since it
#: is a property of the checkpoint, not a runtime choice.
_MMS_SAMPLE_RATE = 16000

#: VITS output samples are float32 in roughly [-1, 1]; scaled to the
#: full signed 16-bit PCM range and clamped defensively in case the
#: model ever produces a slightly out-of-range peak.
_PCM16_MAX = 32767
_PCM16_MIN = -32768
_PCM16_SCALE = 32767.0


class TensorLike(Protocol):
    """An opaque handle to a tokenizer input tensor.

    The provider never inspects an input tensor's contents directly —
    only threads it between the tokenizer's ``BatchEncoding`` and the
    model's forward call — so this protocol requires nothing at all.
    """


class SampleTensorLike(Protocol):
    """The 1-D waveform slice the provider converts to Python floats."""

    def tolist(self) -> list[float]:
        """Return the tensor's values as a flat list of Python floats."""
        ...


class WaveformTensorLike(Protocol):
    """The model's raw batched waveform output (shape: batch x samples)."""

    def __getitem__(self, index: int) -> SampleTensorLike:
        """Return the ``index``-th item in the batch dimension."""
        ...


class VitsOutputLike(Protocol):
    """The slice of ``VitsModel``'s forward-pass output the provider reads."""

    waveform: WaveformTensorLike


class BatchEncodingLike(Protocol):
    """The slice of a tokenizer's ``BatchEncoding`` output the provider reads."""

    def to(self, device: str) -> "BatchEncodingLike":
        """Move every contained tensor to ``device``."""
        ...

    def __getitem__(self, key: str) -> TensorLike:
        """Return the named input tensor (e.g. ``"input_ids"``)."""
        ...


class TokenizerLike(Protocol):
    """The one-call surface of ``transformers.AutoTokenizer`` we use."""

    def __call__(self, text: str, *, return_tensors: str) -> BatchEncodingLike:
        """Tokenize ``text``, returning framework tensors (``return_tensors="pt"``)."""
        ...


class VitsModelLike(Protocol):
    """The surface of ``transformers.VitsModel`` we use."""

    def to(self, device: str) -> "VitsModelLike":
        """Move the model to ``device``, returning the (possibly same) model."""
        ...

    def __call__(self, *, input_ids: TensorLike) -> VitsOutputLike:
        """Run the forward pass, returning an object exposing ``.waveform``."""
        ...


ModelFactory = Callable[[str, str], tuple[VitsModelLike, TokenizerLike]]
"""Builds ``(model, tokenizer)`` from ``(model_name, device)``, with the
model already placed on ``device``."""


def _default_model_factory(
    model_name: str, device: str
) -> tuple[VitsModelLike, TokenizerLike]:
    """Construct the real ``VitsModel``/``AutoTokenizer`` pair."""
    from transformers import AutoTokenizer, VitsModel

    model: VitsModelLike = VitsModel.from_pretrained(model_name).to(device)
    # AutoTokenizer.from_pretrained itself carries no parameter/return
    # annotations (unlike most of transformers==4.57.6, which does ship
    # py.typed) — a narrow, function-level gap, not grounds for a
    # blanket module override like faster-whisper's/pyannote.audio's.
    tokenizer: TokenizerLike = AutoTokenizer.from_pretrained(  # type: ignore[no-untyped-call]
        model_name
    )
    return model, tokenizer


def _float_samples_to_pcm16(samples: list[float]) -> tuple[int, ...]:
    """Scale float samples in roughly [-1, 1] to clamped 16-bit PCM ints."""
    scaled = (round(sample * _PCM16_SCALE) for sample in samples)
    return tuple(max(_PCM16_MIN, min(_PCM16_MAX, value)) for value in scaled)


class MmsTtsProvider(TTSProvider):
    """Local Khmer speech synthesis via Meta's MMS VITS model (ADR-0015).

    Device resolution: when ``device`` is ``auto``/``cuda`` and model
    construction/placement fails, the provider retries once on CPU with
    a logged warning; only raises :class:`TtsUnavailableError` when CPU
    also fails.
    """

    id = "mms-tts"
    name = "MMS-TTS (Khmer)"

    def __init__(
        self,
        model_name: str,
        device: str,
        *,
        model_factory: ModelFactory = _default_model_factory,
    ) -> None:
        """Store configuration; the model/tokenizer are loaded lazily."""
        self._model_name = model_name
        self._device = device
        self._model_factory = model_factory
        self._model: VitsModelLike | None = None
        self._tokenizer: TokenizerLike | None = None
        self._resolved_device: str | None = None
        self._init_lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Load the model/tokenizer if not loaded yet (idempotent, part 18).

        Raises :class:`TtsUnavailableError` when they cannot be
        constructed on any usable device.
        """
        if self._model is not None:
            return
        async with self._init_lock:
            if self._model is not None:
                return
            self._model, self._tokenizer = await asyncio.to_thread(self._load_model)
        LOGGER.info(
            "TTS model loaded: model=%s device=%s",
            self._model_name,
            self._resolved_device,
        )

    async def health_check(self) -> ProviderHealth:
        """Report status without touching the model (part 18: no state change)."""
        try:
            version = importlib.metadata.version("transformers")
        except importlib.metadata.PackageNotFoundError:
            version = "unknown"
        return ProviderHealth(
            status=ProviderStatus.OK,
            version=version,
            model=self._model_name,
            model_loaded=self._model is not None,
        )

    async def synthesize(self, text: str) -> SynthesizedAudio:
        """Synthesize ``text`` to Khmer speech (ADR-0015).

        Loads the model on first call. Any load or inference failure
        raises :class:`TtsUnavailableError`.
        """
        await self.initialize()
        model = self._model
        tokenizer = self._tokenizer
        if model is None or tokenizer is None:
            # defensive: initialize() either set both or raised
            raise TtsUnavailableError("tts model is not loaded")
        started = time.perf_counter()
        result = await asyncio.to_thread(self._run_synthesis, model, tokenizer, text)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        LOGGER.info(
            "Synthesis completed: model=%s device=%s text_length=%d "
            "sample_count=%d duration_ms=%d",
            self._model_name,
            self._resolved_device,
            len(text),
            len(result.samples),
            elapsed_ms,
        )
        return result

    async def shutdown(self) -> None:
        """Drop the loaded model/tokenizer so their memory can be reclaimed."""
        async with self._init_lock:
            was_loaded = self._model is not None
            self._model = None
            self._tokenizer = None
            self._resolved_device = None
        if was_loaded:
            LOGGER.info("TTS model released: model=%s", self._model_name)

    def _load_model(self) -> tuple[VitsModelLike, TokenizerLike]:
        """Build the model/tokenizer, falling back from CUDA to CPU (ADR-0015)."""
        first_attempt_device = (
            "cuda" if self._device in _CUDA_CAPABLE_DEVICES else self._device
        )
        try:
            model, tokenizer = self._model_factory(
                self._model_name, first_attempt_device
            )
        except Exception as error:
            if self._device not in _CUDA_CAPABLE_DEVICES:
                raise TtsUnavailableError("tts model could not be loaded") from error
            LOGGER.warning(
                "Model load failed on device=%s; falling back to cpu (model=%s)",
                first_attempt_device,
                self._model_name,
            )
            try:
                model, tokenizer = self._model_factory(self._model_name, "cpu")
            except Exception as cpu_error:
                raise TtsUnavailableError(
                    "tts model could not be loaded"
                ) from cpu_error
            self._resolved_device = "cpu"
            return model, tokenizer
        self._resolved_device = first_attempt_device
        return model, tokenizer

    def _run_synthesis(
        self, model: VitsModelLike, tokenizer: TokenizerLike, text: str
    ) -> SynthesizedAudio:
        """Run the blocking tokenize+forward pass and shape the typed result."""
        try:
            device = self._resolved_device or "cpu"
            inputs = tokenizer(text, return_tensors="pt").to(device)
            output = model(input_ids=inputs["input_ids"])
            float_samples = output.waveform[0].tolist()
        except Exception as error:
            raise TtsUnavailableError("tts synthesis failed") from error

        pcm_samples = _float_samples_to_pcm16(float_samples)
        return SynthesizedAudio(samples=pcm_samples, sample_rate=_MMS_SAMPLE_RATE)
