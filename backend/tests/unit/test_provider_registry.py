"""Provider registry tests (part 08; ADR-0011, ADR-0012, ADR-0013)."""

import pytest

from backend.app.providers import (
    FasterWhisperProvider,
    MmsTtsProvider,
    OllamaTranslationProvider,
    ProviderCategory,
    ProviderNotRegisteredError,
    ProviderRegistry,
    PyannoteDiarizationProvider,
    default_provider_registry,
)


def test_default_registry_resolves_the_speech_category() -> None:
    """The configured speech provider is Faster-Whisper (ADR-0011)."""
    registry = default_provider_registry()

    provider = registry.get(ProviderCategory.SPEECH)

    assert isinstance(provider, FasterWhisperProvider)
    assert registry.get_speech() is provider


def test_default_registry_resolves_the_diarization_category() -> None:
    """The configured diarization provider is Pyannote (ADR-0012)."""
    registry = default_provider_registry()

    provider = registry.get(ProviderCategory.DIARIZATION)

    assert isinstance(provider, PyannoteDiarizationProvider)
    assert registry.get_diarization() is provider


def test_default_registry_resolves_the_translation_category() -> None:
    """The configured translation provider is Ollama (ADR-0013)."""
    registry = default_provider_registry()

    provider = registry.get(ProviderCategory.TRANSLATION)

    assert isinstance(provider, OllamaTranslationProvider)
    assert registry.get_translation() is provider


def test_default_registry_resolves_the_tts_category() -> None:
    """The configured TTS provider is MMS-TTS (ADR-0015)."""
    registry = default_provider_registry()

    provider = registry.get(ProviderCategory.TTS)

    assert isinstance(provider, MmsTtsProvider)
    assert registry.get_tts() is provider


def test_missing_category_raises_a_clear_error() -> None:
    """Resolving an unregistered category mirrors ``StageNotRegisteredError``."""
    registry = ProviderRegistry()

    with pytest.raises(ProviderNotRegisteredError) as excinfo:
        registry.get(ProviderCategory.SPEECH)

    assert excinfo.value.category is ProviderCategory.SPEECH
    assert "speech" in str(excinfo.value)


def test_register_replaces_the_previous_provider() -> None:
    """Registration is last-write-wins, mirroring ``StageRegistry``."""
    registry = default_provider_registry()
    replacement = FasterWhisperProvider("tiny", "cpu", "int8")

    registry.register(ProviderCategory.SPEECH, replacement)

    assert registry.get(ProviderCategory.SPEECH) is replacement
