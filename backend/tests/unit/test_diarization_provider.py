"""Pyannote diarization provider tests against a fake pipeline (ADR-0012).

Every test injects a fake pipeline factory: no network, no model
download, no GPU, no real Hugging Face token (part 08: "Testability
through mocks"). Gender-estimation tests synthesize pure-tone WAV files
at known frequencies with stdlib ``wave``/``numpy`` and assert the F0
heuristic classifies them in the expected direction.
"""

import asyncio
import logging
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pytest

from backend.app.providers import (
    DiarizationUnavailableError,
    Gender,
    ProviderStatus,
    PyannoteDiarizationProvider,
)
from backend.app.providers.pyannote_diarization_provider import PipelineLike

_AUDIO_PATH = Path("/tmp/audio.wav")
_TOKEN = "a-fake-token"  # noqa: S105 - test fixture, never a real credential


@dataclass
class _FakeSegment:
    start: float
    end: float


@dataclass
class _FakeAnnotation:
    tracks: list[tuple[_FakeSegment, object, str]]

    def itertracks(
        self, *, yield_label: bool
    ) -> list[tuple[_FakeSegment, object, str]]:
        assert yield_label is True
        return self.tracks


@dataclass
class _FakePipeline:
    annotation: _FakeAnnotation
    calls: list[str] = field(default_factory=list)

    def __call__(self, audio_path: str) -> _FakeAnnotation:
        self.calls.append(audio_path)
        return self.annotation


class _ExplodingPipeline:
    def __call__(self, audio_path: str) -> _FakeAnnotation:
        raise RuntimeError("inference blew up")


@dataclass
class _RecordingPipelineFactory:
    """A pipeline factory that records every construction request."""

    pipeline: PipelineLike | None
    should_raise: bool = False
    calls: list[str] = field(default_factory=list)

    def __call__(self, token: str) -> PipelineLike:
        self.calls.append(token)
        if self.should_raise:
            raise RuntimeError("construction blew up")
        assert self.pipeline is not None
        return self.pipeline


def _default_fake_annotation() -> _FakeAnnotation:
    return _FakeAnnotation(
        tracks=[
            (_FakeSegment(1.5, 2.25), object(), "SPEAKER_01"),
            (_FakeSegment(0.0, 1.5), object(), "SPEAKER_00"),
        ]
    )


def _write_tone_wav(
    path: Path,
    *,
    frequency_hz: float,
    duration_s: float = 1.0,
    sample_rate: int = 16000,
    amplitude: int = 10000,
) -> None:
    """Write a mono 16-bit PCM WAV holding a pure sine tone (or silence)."""
    total_samples = int(sample_rate * duration_s)
    if frequency_hz == 0.0:
        waveform = np.zeros(total_samples, dtype=np.int16)
    else:
        t = np.arange(total_samples) / sample_rate
        waveform = (amplitude * np.sin(2 * np.pi * frequency_hz * t)).astype(np.int16)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(waveform.tobytes())


# --- detect_speakers / initialize -------------------------------------------


def test_detect_speakers_maps_tracks_to_ordered_turns() -> None:
    """Seconds become ms and turns come back ordered by ``start_ms``."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    turns = asyncio.run(provider.detect_speakers(_AUDIO_PATH))

    assert len(turns) == 2
    first, second = turns
    assert (first.speaker_label, first.start_ms, first.end_ms) == (
        "SPEAKER_00",
        0,
        1500,
    )
    assert (second.speaker_label, second.start_ms, second.end_ms) == (
        "SPEAKER_01",
        1500,
        2250,
    )
    assert factory.calls == [_TOKEN]


def test_missing_token_raises_without_calling_the_factory() -> None:
    """No token configured -> cheap-fail, the factory is never invoked."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=None, pipeline_factory=factory
    )

    with pytest.raises(DiarizationUnavailableError):
        asyncio.run(provider.detect_speakers(_AUDIO_PATH))

    assert factory.calls == []


def test_pipeline_construction_failure_raises_diarization_unavailable() -> None:
    """A factory that raises on construction becomes ``DiarizationUnavailableError``."""
    factory = _RecordingPipelineFactory(pipeline=None, should_raise=True)
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    with pytest.raises(DiarizationUnavailableError):
        asyncio.run(provider.detect_speakers(_AUDIO_PATH))

    assert factory.calls == [_TOKEN]


def test_pipeline_inference_failure_raises_diarization_unavailable() -> None:
    """A pipeline that raises during inference also falls back (ADR-0012)."""
    factory = _RecordingPipelineFactory(pipeline=_ExplodingPipeline())
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    with pytest.raises(DiarizationUnavailableError):
        asyncio.run(provider.detect_speakers(_AUDIO_PATH))


def test_initialize_is_idempotent() -> None:
    """Repeated ``initialize()``/``detect_speakers()`` load the pipeline once."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    async def scenario() -> None:
        await provider.initialize()
        await provider.detect_speakers(_AUDIO_PATH)
        await provider.detect_speakers(_AUDIO_PATH)

    asyncio.run(scenario())

    assert factory.calls == [_TOKEN]


# --- health_check / shutdown -------------------------------------------------


def test_health_check_reports_without_loading_the_pipeline() -> None:
    """Health checks never modify provider state (part 18)."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    health = asyncio.run(provider.health_check())

    assert factory.calls == []
    assert health.status is ProviderStatus.OK
    assert health.model == "pyannote/speaker-diarization-3.1"
    assert health.model_loaded is False
    assert isinstance(health.version, str) and health.version


def test_health_check_reflects_load_and_shutdown() -> None:
    """``model_loaded`` tracks the lazy load and the shutdown release."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=_TOKEN, pipeline_factory=factory
    )

    async def scenario() -> tuple[bool, bool]:
        await provider.detect_speakers(_AUDIO_PATH)
        loaded = (await provider.health_check()).model_loaded
        await provider.shutdown()
        released = (await provider.health_check()).model_loaded
        return loaded, released

    loaded, released = asyncio.run(scenario())

    assert loaded is True
    assert released is False


def test_provider_identity() -> None:
    """The stable id/name feed the Phase 18 management UI (ADR-0012)."""
    provider = PyannoteDiarizationProvider(huggingface_token=_TOKEN)

    assert provider.id == "pyannote"
    assert provider.name == "Pyannote"


def test_no_token_never_logs_or_embeds_the_token(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """No token means the factory never runs, so nothing token-shaped is logged."""
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=None, pipeline_factory=factory
    )

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(DiarizationUnavailableError) as excinfo,
    ):
        asyncio.run(provider.detect_speakers(_AUDIO_PATH))

    assert _TOKEN not in caplog.text
    assert _TOKEN not in str(excinfo.value)


# --- estimate_gender ----------------------------------------------------------


def test_estimate_gender_classifies_low_pitch_tone_as_male(tmp_path: Path) -> None:
    """A 110 Hz tone (below the 165 Hz crossover) classifies as male."""
    audio_path = tmp_path / "male.wav"
    _write_tone_wav(audio_path, frequency_hz=110.0)
    provider = PyannoteDiarizationProvider(huggingface_token=None)

    result = asyncio.run(provider.estimate_gender(audio_path, ((0, 1000),)))

    assert result.gender is Gender.MALE
    assert result.confidence is not None
    assert 0.0 < result.confidence <= 1.0


def test_estimate_gender_classifies_high_pitch_tone_as_female(tmp_path: Path) -> None:
    """A 220 Hz tone (at/above the 165 Hz crossover) classifies as female."""
    audio_path = tmp_path / "female.wav"
    _write_tone_wav(audio_path, frequency_hz=220.0)
    provider = PyannoteDiarizationProvider(huggingface_token=None)

    result = asyncio.run(provider.estimate_gender(audio_path, ((0, 1000),)))

    assert result.gender is Gender.FEMALE
    assert result.confidence is not None
    assert 0.0 < result.confidence <= 1.0


def test_estimate_gender_returns_unknown_for_silence(tmp_path: Path) -> None:
    """A silent range has no voiced frames -> insufficient signal."""
    audio_path = tmp_path / "silence.wav"
    _write_tone_wav(audio_path, frequency_hz=0.0, amplitude=0)
    provider = PyannoteDiarizationProvider(huggingface_token=None)

    result = asyncio.run(provider.estimate_gender(audio_path, ((0, 1000),)))

    assert result.gender is Gender.UNKNOWN
    assert result.confidence is None


def test_estimate_gender_returns_unknown_for_a_too_short_range(tmp_path: Path) -> None:
    """A range shorter than one analysis frame yields no voiced frames."""
    audio_path = tmp_path / "male.wav"
    _write_tone_wav(audio_path, frequency_hz=110.0)
    provider = PyannoteDiarizationProvider(huggingface_token=None)

    result = asyncio.run(provider.estimate_gender(audio_path, ((0, 5),)))

    assert result.gender is Gender.UNKNOWN
    assert result.confidence is None


def test_estimate_gender_does_not_require_or_load_a_pipeline(tmp_path: Path) -> None:
    """Gender estimation is independent of the diarization pipeline."""
    audio_path = tmp_path / "male.wav"
    _write_tone_wav(audio_path, frequency_hz=110.0)
    factory = _RecordingPipelineFactory(
        pipeline=_FakePipeline(annotation=_default_fake_annotation())
    )
    provider = PyannoteDiarizationProvider(
        huggingface_token=None, pipeline_factory=factory
    )

    asyncio.run(provider.estimate_gender(audio_path, ((0, 1000),)))

    assert factory.calls == []
    health = asyncio.run(provider.health_check())
    assert health.model_loaded is False
