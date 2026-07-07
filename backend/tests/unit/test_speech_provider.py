"""Faster-Whisper provider tests against a fake model (ADR-0011).

Every test injects a fake model factory: no network, no model download,
no GPU (part 08: "Testability through mocks").
"""

import asyncio
import json
import logging
import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from backend.app.providers import (
    FasterWhisperProvider,
    ModelUnavailableError,
    ProviderStatus,
    TranscriptionError,
)

_AUDIO_PATH = Path("/tmp/audio.wav")


@dataclass
class _FakeSegment:
    start: float
    end: float
    text: str
    avg_logprob: float


@dataclass
class _FakeInfo:
    language: str
    language_probability: float


@dataclass
class _FakeModel:
    segments: list[_FakeSegment]
    info: _FakeInfo
    transcribe_calls: list[tuple[str, bool]] = field(default_factory=list)

    def transcribe(
        self, audio: str, *, vad_filter: bool
    ) -> tuple[Iterator[_FakeSegment], _FakeInfo]:
        self.transcribe_calls.append((audio, vad_filter))
        return iter(self.segments), self.info


class _ExplodingModel:
    def transcribe(
        self, audio: str, *, vad_filter: bool
    ) -> tuple[Iterator[_FakeSegment], _FakeInfo]:
        raise RuntimeError("engine blew up")


@dataclass
class _RecordingFactory:
    """A model factory that records every construction request."""

    model: _FakeModel | _ExplodingModel
    fail_on_devices: frozenset[str] = frozenset()
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def __call__(
        self, model_name: str, device: str, compute_type: str
    ) -> _FakeModel | _ExplodingModel:
        self.calls.append((model_name, device, compute_type))
        if device in self.fail_on_devices:
            raise RuntimeError(f"no such device: {device}")
        return self.model


def _default_fake_model() -> _FakeModel:
    return _FakeModel(
        segments=[
            _FakeSegment(start=0.0, end=1.5, text=" Hello there. ", avg_logprob=-0.25),
            _FakeSegment(start=1.5, end=2.25, text=" Bye.", avg_logprob=-0.5),
        ],
        info=_FakeInfo(language="en", language_probability=0.98),
    )


def _make_provider(
    factory: _RecordingFactory, *, device: str = "auto"
) -> FasterWhisperProvider:
    return FasterWhisperProvider(
        "large-v3", device, "auto", model_factory=factory
    )


def test_transcribe_maps_segments_language_and_confidence() -> None:
    """Seconds become ms, text is stripped, confidence is exp(avg_logprob)."""
    factory = _RecordingFactory(model=_default_fake_model())
    provider = _make_provider(factory)

    result = asyncio.run(provider.transcribe(_AUDIO_PATH))

    assert result.language == "en"
    assert result.language_confidence == pytest.approx(0.98)
    assert len(result.segments) == 2
    first, second = result.segments
    assert (first.start_ms, first.end_ms) == (0, 1500)
    assert (second.start_ms, second.end_ms) == (1500, 2250)
    assert first.text == "Hello there."
    assert second.text == "Bye."
    assert first.confidence == pytest.approx(math.exp(-0.25))
    assert second.confidence == pytest.approx(math.exp(-0.5))


def test_transcribe_passes_vad_filter_and_path() -> None:
    """The provider folds VAD into transcription (ADR-0011)."""
    model = _default_fake_model()
    provider = _make_provider(_RecordingFactory(model=model))

    asyncio.run(provider.transcribe(_AUDIO_PATH))

    assert model.transcribe_calls == [(str(_AUDIO_PATH), True)]


def test_raw_json_carries_the_provider_native_segments() -> None:
    """``raw_json`` is valid JSON holding the unconverted segment output."""
    provider = _make_provider(_RecordingFactory(model=_default_fake_model()))

    result = asyncio.run(provider.transcribe(_AUDIO_PATH))

    payload = json.loads(result.raw_json)
    assert payload["language"] == "en"
    assert payload["language_probability"] == pytest.approx(0.98)
    assert payload["segments"] == [
        {"start": 0.0, "end": 1.5, "text": " Hello there. ", "avg_logprob": -0.25},
        {"start": 1.5, "end": 2.25, "text": " Bye.", "avg_logprob": -0.5},
    ]


def test_model_loads_lazily_and_only_once() -> None:
    """No load at construction; one load across repeated transcriptions."""
    factory = _RecordingFactory(model=_default_fake_model())
    provider = _make_provider(factory)

    assert factory.calls == []

    async def scenario() -> None:
        await provider.transcribe(_AUDIO_PATH)
        await provider.transcribe(_AUDIO_PATH)

    asyncio.run(scenario())

    assert factory.calls == [("large-v3", "auto", "auto")]


def test_initialize_is_idempotent() -> None:
    """Repeated ``initialize()`` calls construct the model once (part 18)."""
    factory = _RecordingFactory(model=_default_fake_model())
    provider = _make_provider(factory)

    async def scenario() -> None:
        await provider.initialize()
        await provider.initialize()

    asyncio.run(scenario())

    assert len(factory.calls) == 1


def test_cuda_failure_falls_back_to_cpu_with_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A CUDA init failure retries on CPU instead of failing (ADR-0011)."""
    factory = _RecordingFactory(
        model=_default_fake_model(), fail_on_devices=frozenset({"auto", "cuda"})
    )
    provider = _make_provider(factory)

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(provider.transcribe(_AUDIO_PATH))

    assert factory.calls == [
        ("large-v3", "auto", "auto"),
        ("large-v3", "cpu", "auto"),
    ]
    assert result.language == "en"
    assert "falling back to cpu" in caplog.text


def test_load_failure_on_every_device_raises_model_unavailable() -> None:
    """CUDA and CPU both failing surfaces as ``ModelUnavailableError``."""
    factory = _RecordingFactory(
        model=_default_fake_model(),
        fail_on_devices=frozenset({"auto", "cuda", "cpu"}),
    )
    provider = _make_provider(factory)

    with pytest.raises(ModelUnavailableError):
        asyncio.run(provider.initialize())


def test_explicit_cpu_load_failure_does_not_retry() -> None:
    """The CUDA→CPU fallback only applies to CUDA-capable device requests."""
    factory = _RecordingFactory(
        model=_default_fake_model(), fail_on_devices=frozenset({"cpu"})
    )
    provider = _make_provider(factory, device="cpu")

    with pytest.raises(ModelUnavailableError):
        asyncio.run(provider.initialize())

    assert factory.calls == [("large-v3", "cpu", "auto")]


def test_engine_failure_during_transcription_raises_transcription_error() -> None:
    """An engine crash on bad audio surfaces as ``TranscriptionError``."""
    provider = _make_provider(_RecordingFactory(model=_ExplodingModel()))

    with pytest.raises(TranscriptionError):
        asyncio.run(provider.transcribe(_AUDIO_PATH))


def test_health_check_reports_without_loading_the_model() -> None:
    """Health checks never modify provider state (part 18)."""
    factory = _RecordingFactory(model=_default_fake_model())
    provider = _make_provider(factory)

    health = asyncio.run(provider.health_check())

    assert factory.calls == []
    assert health.status is ProviderStatus.OK
    assert health.model == "large-v3"
    assert health.model_loaded is False
    assert isinstance(health.version, str) and health.version


def test_health_check_reflects_load_and_shutdown() -> None:
    """``model_loaded`` tracks the lazy load and the shutdown release."""
    factory = _RecordingFactory(model=_default_fake_model())
    provider = _make_provider(factory)

    async def scenario() -> tuple[bool, bool]:
        await provider.transcribe(_AUDIO_PATH)
        loaded = (await provider.health_check()).model_loaded
        await provider.shutdown()
        released = (await provider.health_check()).model_loaded
        return loaded, released

    loaded, released = asyncio.run(scenario())

    assert loaded is True
    assert released is False


def test_provider_identity() -> None:
    """The stable id feeds ``Transcript.provider`` (ADR-0011)."""
    provider = _make_provider(_RecordingFactory(model=_default_fake_model()))

    assert provider.id == "faster-whisper"
    assert provider.name == "Faster-Whisper"
