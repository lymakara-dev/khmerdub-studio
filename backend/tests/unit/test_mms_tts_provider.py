"""MMS-TTS provider tests against a fake model+tokenizer (ADR-0015).

Every test injects a fake model factory: no network, no model download,
no GPU (part 08: "Testability through mocks"). The real
``facebook/mms-tts-khm`` checkpoint is exercised separately, outside
pytest, as this phase's live sanity check.
"""

import asyncio
import logging
from dataclasses import dataclass, field

import pytest

from backend.app.providers import MmsTtsProvider, ProviderStatus, TtsUnavailableError

_MODEL_NAME = "facebook/mms-tts-khm"


@dataclass
class _FakeInputTensor:
    """Opaque input-tensor stand-in; the provider never inspects it."""


@dataclass
class _FakeSampleTensor:
    values: list[float]

    def tolist(self) -> list[float]:
        return list(self.values)


@dataclass
class _FakeWaveform:
    batch: list[list[float]]

    def __getitem__(self, index: int) -> _FakeSampleTensor:
        return _FakeSampleTensor(self.batch[index])


@dataclass
class _FakeOutput:
    waveform: _FakeWaveform


@dataclass
class _FakeBatchEncoding:
    device: str = "cpu"

    def to(self, device: str) -> "_FakeBatchEncoding":
        return _FakeBatchEncoding(device=device)

    def __getitem__(self, key: str) -> _FakeInputTensor:
        assert key == "input_ids"
        return _FakeInputTensor()


@dataclass
class _FakeTokenizer:
    calls: list[str] = field(default_factory=list)

    def __call__(self, text: str, *, return_tensors: str) -> _FakeBatchEncoding:
        assert return_tensors == "pt"
        self.calls.append(text)
        return _FakeBatchEncoding()


@dataclass
class _FakeModel:
    samples: list[float]
    to_calls: list[str] = field(default_factory=list)
    call_count: int = 0

    def to(self, device: str) -> "_FakeModel":
        self.to_calls.append(device)
        return self

    def __call__(self, *, input_ids: _FakeInputTensor) -> _FakeOutput:
        self.call_count += 1
        return _FakeOutput(waveform=_FakeWaveform([self.samples]))


class _ExplodingModel:
    def to(self, device: str) -> "_ExplodingModel":
        return self

    def __call__(self, *, input_ids: _FakeInputTensor) -> _FakeOutput:
        raise RuntimeError("inference blew up")


@dataclass
class _RecordingFactory:
    """A model factory that records every construction request."""

    model: _FakeModel | _ExplodingModel
    tokenizer: _FakeTokenizer
    fail_on_devices: frozenset[str] = frozenset()
    calls: list[tuple[str, str]] = field(default_factory=list)

    def __call__(
        self, model_name: str, device: str
    ) -> tuple[_FakeModel | _ExplodingModel, _FakeTokenizer]:
        self.calls.append((model_name, device))
        if device in self.fail_on_devices:
            raise RuntimeError(f"no such device: {device}")
        return self.model, self.tokenizer


def _default_fake_model(samples: list[float] | None = None) -> _FakeModel:
    default_samples = [0.5, -0.5, 1.0, -1.0, 0.0]
    return _FakeModel(samples=samples if samples is not None else default_samples)


def _make_provider(
    factory: _RecordingFactory, *, device: str = "auto"
) -> MmsTtsProvider:
    return MmsTtsProvider(_MODEL_NAME, device, model_factory=factory)


# --- synthesize: shape and conversion -----------------------------------------


def test_synthesize_returns_expected_sample_rate() -> None:
    """``sample_rate`` is MMS-TTS's fixed 16000 Hz (ADR-0015)."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    result = asyncio.run(provider.synthesize("សួស្តី"))

    assert result.sample_rate == 16000


def test_synthesize_converts_float_samples_to_clamped_pcm16() -> None:
    """Float samples in [-1, 1] scale to int16, clamped at the extremes."""
    factory = _RecordingFactory(
        model=_default_fake_model([0.5, -0.5, 1.0, -1.0, 0.0, 2.0, -2.0]),
        tokenizer=_FakeTokenizer(),
    )
    provider = _make_provider(factory)

    result = asyncio.run(provider.synthesize("text"))

    assert result.samples == (16384, -16384, 32767, -32767, 0, 32767, -32768)
    assert all(isinstance(sample, int) for sample in result.samples)


def test_synthesize_passes_text_to_the_tokenizer() -> None:
    """The provider tokenizes the exact input text."""
    tokenizer = _FakeTokenizer()
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=tokenizer)
    provider = _make_provider(factory)

    asyncio.run(provider.synthesize("hello khmer"))

    assert tokenizer.calls == ["hello khmer"]


# --- lazy load / idempotence --------------------------------------------------


def test_model_loads_lazily_and_only_once() -> None:
    """No load at construction; one load across repeated syntheses."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    assert factory.calls == []

    async def scenario() -> None:
        await provider.synthesize("one")
        await provider.synthesize("two")

    asyncio.run(scenario())

    assert factory.calls == [(_MODEL_NAME, "cuda")]


def test_initialize_is_idempotent() -> None:
    """Repeated ``initialize()`` calls construct the model once (part 18)."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    async def scenario() -> None:
        await provider.initialize()
        await provider.initialize()

    asyncio.run(scenario())

    assert len(factory.calls) == 1


# --- CUDA -> CPU fallback ------------------------------------------------------


def test_cuda_failure_falls_back_to_cpu_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A CUDA init failure retries on CPU instead of failing (ADR-0015)."""
    factory = _RecordingFactory(
        model=_default_fake_model(),
        tokenizer=_FakeTokenizer(),
        fail_on_devices=frozenset({"cuda"}),
    )
    provider = _make_provider(factory, device="auto")

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(provider.synthesize("text"))

    assert factory.calls == [(_MODEL_NAME, "cuda"), (_MODEL_NAME, "cpu")]
    assert result.sample_rate == 16000
    assert "falling back to cpu" in caplog.text


def test_explicit_cuda_device_also_falls_back() -> None:
    """An explicit ``device="cuda"`` config falls back too, like ``"auto"``."""
    factory = _RecordingFactory(
        model=_default_fake_model(),
        tokenizer=_FakeTokenizer(),
        fail_on_devices=frozenset({"cuda"}),
    )
    provider = _make_provider(factory, device="cuda")

    asyncio.run(provider.synthesize("text"))

    assert factory.calls == [(_MODEL_NAME, "cuda"), (_MODEL_NAME, "cpu")]


def test_load_failure_on_every_device_raises_tts_unavailable() -> None:
    """CUDA and CPU both failing surfaces as ``TtsUnavailableError``."""
    factory = _RecordingFactory(
        model=_default_fake_model(),
        tokenizer=_FakeTokenizer(),
        fail_on_devices=frozenset({"cuda", "cpu"}),
    )
    provider = _make_provider(factory)

    with pytest.raises(TtsUnavailableError):
        asyncio.run(provider.initialize())


def test_explicit_cpu_load_failure_does_not_retry() -> None:
    """The CUDA->CPU fallback only applies to CUDA-capable device requests."""
    factory = _RecordingFactory(
        model=_default_fake_model(),
        tokenizer=_FakeTokenizer(),
        fail_on_devices=frozenset({"cpu"}),
    )
    provider = _make_provider(factory, device="cpu")

    with pytest.raises(TtsUnavailableError):
        asyncio.run(provider.initialize())

    assert factory.calls == [(_MODEL_NAME, "cpu")]


# --- inference failure ---------------------------------------------------------


def test_engine_failure_during_synthesis_raises_tts_unavailable() -> None:
    """An engine crash during inference surfaces as ``TtsUnavailableError``."""
    factory = _RecordingFactory(model=_ExplodingModel(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    with pytest.raises(TtsUnavailableError):
        asyncio.run(provider.synthesize("text"))


# --- health check / shutdown ----------------------------------------------------


def test_health_check_reports_without_loading_the_model() -> None:
    """Health checks never modify provider state (part 18)."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    health = asyncio.run(provider.health_check())

    assert factory.calls == []
    assert health.status is ProviderStatus.OK
    assert health.model == _MODEL_NAME
    assert health.model_loaded is False
    assert isinstance(health.version, str) and health.version


def test_health_check_reflects_load_and_shutdown() -> None:
    """``model_loaded`` tracks the lazy load and the shutdown release."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    async def scenario() -> tuple[bool, bool]:
        await provider.synthesize("text")
        loaded = (await provider.health_check()).model_loaded
        await provider.shutdown()
        released = (await provider.health_check()).model_loaded
        return loaded, released

    loaded, released = asyncio.run(scenario())

    assert loaded is True
    assert released is False


def test_provider_identity() -> None:
    """The stable id feeds provider-selection lookups (ADR-0015)."""
    factory = _RecordingFactory(model=_default_fake_model(), tokenizer=_FakeTokenizer())
    provider = _make_provider(factory)

    assert provider.id == "mms-tts"
    assert provider.name == "MMS-TTS (Khmer)"
