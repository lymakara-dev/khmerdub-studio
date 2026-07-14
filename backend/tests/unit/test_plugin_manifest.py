"""Plugin manifest parsing and SDK-version compatibility tests (ADR-0022)."""

from pathlib import Path

import pytest

from backend.app.providers.plugin_manifest import (
    PLUGIN_SDK_VERSION,
    PluginManifestError,
    is_sdk_compatible,
    parse_manifest,
)
from backend.app.providers.registry import ProviderCategory

_VALID_TOML = """
name = "my-translator"
version = "1.0.0"
provider_type = "translation"
entry_point = "provider:MyTranslationProvider"
minimum_sdk_version = "1.0.0"
"""


def test_parse_manifest_reads_all_five_fields(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.toml"
    manifest_path.write_text(_VALID_TOML, encoding="utf-8")

    manifest = parse_manifest(manifest_path)

    assert manifest.name == "my-translator"
    assert manifest.version == "1.0.0"
    assert manifest.provider_type is ProviderCategory.TRANSLATION
    assert manifest.entry_point == "provider:MyTranslationProvider"
    assert manifest.minimum_sdk_version == "1.0.0"


def test_parse_manifest_accepts_diarization_as_a_syntactically_valid_category(
    tmp_path: Path,
) -> None:
    """Category-pluggability policy lives in the loader (Task 2), not here."""
    manifest_path = tmp_path / "manifest.toml"
    manifest_path.write_text(
        _VALID_TOML.replace(
            'provider_type = "translation"', 'provider_type = "diarization"'
        ),
        encoding="utf-8",
    )

    manifest = parse_manifest(manifest_path)

    assert manifest.provider_type is ProviderCategory.DIARIZATION


def test_parse_manifest_rejects_malformed_toml(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.toml"
    manifest_path.write_text("this is not [ valid toml", encoding="utf-8")

    with pytest.raises(PluginManifestError):
        parse_manifest(manifest_path)


def test_parse_manifest_rejects_a_missing_required_key(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.toml"
    manifest_path.write_text(
        'name = "my-translator"\nversion = "1.0.0"\n', encoding="utf-8"
    )

    with pytest.raises(PluginManifestError, match="missing required key"):
        parse_manifest(manifest_path)


def test_parse_manifest_rejects_an_unknown_provider_type(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.toml"
    manifest_path.write_text(
        _VALID_TOML.replace(
            'provider_type = "translation"', 'provider_type = "exporter"'
        ),
        encoding="utf-8",
    )

    with pytest.raises(PluginManifestError, match="unknown provider_type"):
        parse_manifest(manifest_path)


def test_parse_manifest_rejects_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(PluginManifestError):
        parse_manifest(tmp_path / "does-not-exist.toml")


def test_sdk_compatible_when_minimum_equals_running_version() -> None:
    assert is_sdk_compatible(PLUGIN_SDK_VERSION) is True


def test_sdk_compatible_when_minimum_is_older() -> None:
    assert is_sdk_compatible("0.9.0") is True


def test_sdk_incompatible_when_minimum_is_newer() -> None:
    assert is_sdk_compatible("99.0.0") is False


def test_sdk_compatibility_check_rejects_a_malformed_version_string() -> None:
    with pytest.raises(PluginManifestError):
        is_sdk_compatible("not-a-version")
