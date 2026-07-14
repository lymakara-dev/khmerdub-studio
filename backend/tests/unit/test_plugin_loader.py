"""Plugin discovery and dynamic loading tests (ADR-0022)."""

from pathlib import Path

import pytest

from backend.app.providers.plugin_loader import (
    PluginConfigurationError,
    default_discover_plugins,
    parse_enabled_plugins,
    resolve_enabled_plugins,
)
from backend.app.providers.registry import ProviderCategory

_VALID_MANIFEST = """
name = "{name}"
version = "1.0.0"
provider_type = "{provider_type}"
entry_point = "provider:{class_name}"
minimum_sdk_version = "1.0.0"
"""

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


def _write_plugin(
    plugins_dir: Path,
    plugin_name: str,
    *,
    provider_type: str = "translation",
    class_name: str = "FixtureTranslationProvider",
    manifest_text: str | None = None,
    module_text: str | None = None,
) -> Path:
    plugin_dir = plugins_dir / plugin_name
    plugin_dir.mkdir(parents=True)
    manifest = manifest_text or _VALID_MANIFEST.format(
        name=plugin_name, provider_type=provider_type, class_name=class_name
    )
    (plugin_dir / "manifest.toml").write_text(manifest, encoding="utf-8")
    if module_text is None:
        module_text = _TRANSLATION_PROVIDER_MODULE.format(
            class_name=class_name, plugin_name=plugin_name
        )
    (plugin_dir / "provider.py").write_text(module_text, encoding="utf-8")
    return plugin_dir


def test_discover_plugins_returns_empty_tuple_for_a_missing_directory(
    tmp_path: Path,
) -> None:
    result = default_discover_plugins(tmp_path / "does-not-exist")

    assert result == ()


def test_discover_plugins_does_not_create_the_directory(tmp_path: Path) -> None:
    missing = tmp_path / "plugins"

    default_discover_plugins(missing)

    assert not missing.exists()


def test_discover_plugins_loads_a_valid_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "loads-a-valid-plugin"
    _write_plugin(plugins_dir, "fixture-translator")

    result = default_discover_plugins(plugins_dir)

    assert len(result) == 1
    plugin = result[0]
    assert plugin.status == "loaded"
    assert plugin.error is None
    assert plugin.manifest is not None
    assert plugin.manifest.name == "fixture-translator"
    assert plugin.provider_class is not None
    assert plugin.provider_class.__name__ == "FixtureTranslationProvider"


def test_discover_plugins_skips_a_directory_with_no_manifest(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "no-manifest"
    (plugins_dir / "stray").mkdir(parents=True)

    result = default_discover_plugins(plugins_dir)

    assert len(result) == 1
    assert result[0].status == "failed"
    assert result[0].manifest is None


def test_discover_plugins_marks_malformed_manifest_as_failed(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "malformed"
    _write_plugin(
        plugins_dir, "bad-manifest", manifest_text="not [ valid toml"
    )

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert "could not read/parse TOML" in (result[0].error or "")


def test_discover_plugins_marks_diarization_provider_type_as_failed(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "diarization-plugin"
    _write_plugin(plugins_dir, "fixture-diarizer", provider_type="diarization")

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert "not plugin-loadable" in (result[0].error or "")


def test_discover_plugins_marks_incompatible_sdk_version_as_failed(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "incompatible"
    _write_plugin(
        plugins_dir,
        "fixture-translator",
        manifest_text=_VALID_MANIFEST.format(
            name="fixture-translator",
            provider_type="translation",
            class_name="FixtureTranslationProvider",
        ).replace('minimum_sdk_version = "1.0.0"', 'minimum_sdk_version = "99.0.0"'),
    )

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert "requires SDK" in (result[0].error or "")


def test_discover_plugins_marks_missing_entry_point_module_as_failed(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "missing-module"
    plugin_dir = plugins_dir / "fixture-translator"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.toml").write_text(
        _VALID_MANIFEST.format(
            name="fixture-translator",
            provider_type="translation",
            class_name="FixtureTranslationProvider",
        ),
        encoding="utf-8",
    )

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert "entry_point module not found" in (result[0].error or "")


def test_discover_plugins_marks_wrong_abc_as_failed(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "wrong-abc"
    _write_plugin(
        plugins_dir,
        "fixture-translator",
        provider_type="speech",
        module_text=_TRANSLATION_PROVIDER_MODULE.format(
            class_name="FixtureTranslationProvider", plugin_name="fixture-translator"
        ),
    )

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert "does not implement" in (result[0].error or "")


def test_discover_plugins_marks_import_error_as_failed(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "import-error"
    _write_plugin(
        plugins_dir,
        "fixture-translator",
        module_text="import this_module_does_not_exist\n",
    )

    result = default_discover_plugins(plugins_dir)

    assert result[0].status == "failed"
    assert result[0].error is not None


def test_discover_plugins_cache_is_keyed_by_plugins_dir_not_shared(
    tmp_path: Path,
) -> None:
    """A bare no-arg cache would leak the first call's result across tests."""
    first_dir = tmp_path / "first"
    _write_plugin(first_dir, "fixture-translator")
    second_dir = tmp_path / "second"

    first_result = default_discover_plugins(first_dir)
    second_result = default_discover_plugins(second_dir)

    assert len(first_result) == 1
    assert len(second_result) == 0


def test_parse_enabled_plugins_splits_and_strips() -> None:
    assert parse_enabled_plugins(" a, b ,c") == ("a", "b", "c")


def test_parse_enabled_plugins_empty_string_is_empty_tuple() -> None:
    assert parse_enabled_plugins("") == ()


def test_parse_enabled_plugins_drops_empty_segments() -> None:
    assert parse_enabled_plugins("a,,b,") == ("a", "b")


def test_resolve_enabled_plugins_returns_empty_dict_when_none_enabled(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "resolve-none"
    _write_plugin(plugins_dir, "fixture-translator")
    discovered = default_discover_plugins(plugins_dir)

    resolved = resolve_enabled_plugins(discovered, enabled=())

    assert resolved == {}


def test_resolve_enabled_plugins_activates_a_named_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "resolve-one"
    _write_plugin(plugins_dir, "fixture-translator")
    discovered = default_discover_plugins(plugins_dir)

    resolved = resolve_enabled_plugins(discovered, enabled=("fixture-translator",))

    assert set(resolved) == {ProviderCategory.TRANSLATION}
    assert resolved[ProviderCategory.TRANSLATION].manifest is not None
    assert resolved[ProviderCategory.TRANSLATION].manifest.name == "fixture-translator"


def test_resolve_enabled_plugins_ignores_a_name_with_no_loaded_plugin(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "resolve-missing-name"
    resolved = resolve_enabled_plugins(
        default_discover_plugins(plugins_dir), enabled=("not-discovered",)
    )

    assert resolved == {}


def test_resolve_enabled_plugins_ignores_a_failed_plugin_even_if_named(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "resolve-failed"
    _write_plugin(plugins_dir, "bad-manifest", manifest_text="not [ valid toml")
    discovered = default_discover_plugins(plugins_dir)

    resolved = resolve_enabled_plugins(discovered, enabled=("bad-manifest",))

    assert resolved == {}


def test_resolve_enabled_plugins_raises_on_same_category_conflict(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "resolve-conflict"
    _write_plugin(
        plugins_dir, "translator-one", class_name="TranslatorOne"
    )
    _write_plugin(
        plugins_dir, "translator-two", class_name="TranslatorTwo"
    )
    discovered = default_discover_plugins(plugins_dir)

    with pytest.raises(PluginConfigurationError):
        resolve_enabled_plugins(
            discovered, enabled=("translator-one", "translator-two")
        )
