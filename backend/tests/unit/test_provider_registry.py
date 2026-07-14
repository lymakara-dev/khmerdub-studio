"""Provider registry tests (part 08; ADR-0011, ADR-0012, ADR-0013)."""

import asyncio
from pathlib import Path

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
from backend.app.providers.plugin_loader import PluginConfigurationError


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


_TRANSLATION_PROVIDER_MODULE = '''
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.base import ProviderHealth, ProviderStatus


class {class_name}(TranslationProvider):
    id = "{plugin_name}"
    name = "Fixture Translator"

    async def initialize(self) -> None:
        pass

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="1.0.0",
            model="fixture",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        pass

    async def translate(self, text: str) -> str:
        return f"[km] {{text}}"

    async def translate_batch(self, texts):
        return tuple(f"[km] {{t}}" for t in texts)

    async def supported_languages(self):
        return ("km",)

    async def refine(self, text: str) -> str:
        return text

    async def refine_batch(self, texts):
        return tuple(texts)
'''


def _write_translation_plugin(plugins_dir: Path, name: str, class_name: str) -> None:
    plugin_dir = plugins_dir / name
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.toml").write_text(
        f'name = "{name}"\n'
        'version = "1.0.0"\n'
        'provider_type = "translation"\n'
        f'entry_point = "provider:{class_name}"\n'
        'minimum_sdk_version = "1.0.0"\n',
        encoding="utf-8",
    )
    (plugin_dir / "provider.py").write_text(
        _TRANSLATION_PROVIDER_MODULE.format(class_name=class_name, plugin_name=name),
        encoding="utf-8",
    )


def test_default_registry_ignores_a_discovered_but_not_enabled_plugin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.config import Settings

    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(
        plugins_dir, "fixture-translator", "FixtureTranslationProvider"
    )
    fake_settings = Settings(data_directory=tmp_path, enabled_plugins="")
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    registry = default_provider_registry()

    assert isinstance(registry.get_translation(), OllamaTranslationProvider)


def test_default_registry_substitutes_an_enabled_plugin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.config import Settings

    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(
        plugins_dir, "fixture-translator", "FixtureTranslationProvider"
    )
    fake_settings = Settings(
        data_directory=tmp_path, enabled_plugins="fixture-translator"
    )
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    registry = default_provider_registry()

    provider = registry.get_translation()
    assert provider.__class__.__name__ == "FixtureTranslationProvider"
    # untouched category
    assert isinstance(registry.get_speech(), FasterWhisperProvider)


def test_the_substituted_plugin_provider_actually_translates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.config import Settings

    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(
        plugins_dir, "fixture-translator", "FixtureTranslationProvider"
    )
    fake_settings = Settings(
        data_directory=tmp_path, enabled_plugins="fixture-translator"
    )
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    registry = default_provider_registry()

    async def scenario() -> str:
        return await registry.get_translation().translate("hello")

    result = asyncio.run(scenario())

    assert result == "[km] hello"


def test_default_registry_raises_on_two_enabled_plugins_same_category(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.config import Settings

    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "translator-one", "TranslatorOne")
    _write_translation_plugin(plugins_dir, "translator-two", "TranslatorTwo")
    fake_settings = Settings(
        data_directory=tmp_path, enabled_plugins="translator-one,translator-two"
    )
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    with pytest.raises(PluginConfigurationError):
        default_provider_registry()
