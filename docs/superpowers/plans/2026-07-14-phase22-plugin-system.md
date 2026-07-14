# Phase 22 — Plugin System Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let third-party code provide Speech/Translation/TTS providers that register through the existing `ProviderRegistry` via a filesystem-discovered plugin manifest, without touching core code (ADR-0022).

**Architecture:** A new plugin loader (`backend/app/providers/plugin_manifest.py` + `plugin_loader.py`) scans `<data_directory>/plugins/`, parses each subdirectory's `manifest.toml`, checks SDK-version compatibility, dynamically imports the entry-point class, and verifies it implements the right category ABC — never raising for a single bad plugin. `default_provider_registry()` (`registry.py`) substitutes a plugin's provider for its category only when the plugin's name is also listed in the new `Settings.enabled_plugins` whitelisted setting. A new `GET /api/v1/plugins` endpoint gives read-only visibility.

**Tech Stack:** Python 3.13 stdlib `tomllib` (manifest parsing) + `importlib.util` (dynamic import, no `sys.path` mutation, no pip install) + existing FastAPI/pydantic stack. No new dependencies.

## Global Constraints

* Manifest format: TOML, five fields exactly — `name`, `version`, `provider_type`, `entry_point`, `minimum_sdk_version` (ADR-0022).
* `entry_point` is `"module:ClassName"`, resolved relative to the plugin's own directory as `<plugin_dir>/<module>.py`.
* Provider scope: Speech, Translation, TTS only. A `provider_type = "diarization"` manifest is a discovery failure (`status="failed"`), not silently ignored.
* Activation is explicit opt-in via `Settings.enabled_plugins` (a comma-separated `str`, **not** `tuple[str, ...]` — `settings_registry.py`'s `validate_value`/`serialize_value`/`registered_type_name` only support `bool | int | str`). Zero plugins enabled = zero behavior change from before this phase.
* Two enabled plugins targeting the same category is a hard `PluginConfigurationError`, raised once at app startup (fail fast) — never a silent pick.
* Every other per-plugin failure (bad TOML, incompatible version, import error, wrong ABC) is skip-and-continue: logged as a warning, recorded as `status="failed"` with a human-readable `error` string, app boots normally.
* Plugin discovery never creates `<data_directory>/plugins/` — a missing directory yields zero plugins. It is read-only.
* `default_discover_plugins(plugins_dir: Path)` is `@lru_cache(maxsize=None)` **keyed by `plugins_dir`**, not a bare no-arg cache — this is required for test isolation (see `backend/tests/conftest.py`'s `_isolated_process_settings` fixture docstring for why a process-wide cache silently leaks stale results across tests with different `tmp_path` directories).
* Plugin provider classes must be constructable with **zero required arguments** — the manifest has no plugin-specific config field; a plugin needing its own configuration reads it directly via `backend.app.config.get_settings()` inside its own `__init__`/`initialize()`, the same public entry point built-in providers' constructors are handed values from.
* No sandboxing, no permission enforcement, no signing this phase (ADR-0022).
* No frontend/IPC surface this phase — backend + one read-only HTTP endpoint only.

---

### Task 1: Plugin manifest parsing

**Files:**
- Create: `backend/app/providers/plugin_manifest.py`
- Test: `backend/tests/unit/test_plugin_manifest.py`

**Interfaces:**
- Consumes: `backend.app.providers.registry.ProviderCategory` (existing enum: `SPEECH`, `DIARIZATION`, `TRANSLATION`, `TTS`).
- Produces: `PLUGIN_SDK_VERSION: str`, `PluginManifestError(ValueError)`, `PluginManifest` (frozen dataclass: `name: str`, `version: str`, `provider_type: ProviderCategory`, `entry_point: str`, `minimum_sdk_version: str`), `parse_manifest(path: Path) -> PluginManifest`, `is_sdk_compatible(minimum_sdk_version: str) -> bool`. Task 2 imports all of these.

- [ ] **Step 1: Write the failing tests**

```python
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
        _VALID_TOML.replace('provider_type = "translation"', 'provider_type = "diarization"'),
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
        _VALID_TOML.replace('provider_type = "translation"', 'provider_type = "exporter"'),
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest backend/tests/unit/test_plugin_manifest.py -v`
Expected: FAIL/ERROR — `ModuleNotFoundError: No module named 'backend.app.providers.plugin_manifest'`

- [ ] **Step 3: Write the implementation**

```python
"""Plugin manifest parsing and SDK-version compatibility (ADR-0022).

A manifest is a per-plugin ``manifest.toml`` under a plugin's own
subdirectory of ``<data_directory>/plugins/`` (part 08, Plugin
Support). Parsing and version-compatibility checks are pure, with no
filesystem side effects beyond reading the one file passed in. Which
``provider_type`` values are actually pluggable in this SDK version is
a loader-level policy decision (``plugin_loader.py``), not enforced
here — this module only validates that the manifest names a real
:class:`~backend.app.providers.registry.ProviderCategory`.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from backend.app.providers.registry import ProviderCategory

PLUGIN_SDK_VERSION = "1.0.0"

_REQUIRED_KEYS = (
    "name",
    "version",
    "provider_type",
    "entry_point",
    "minimum_sdk_version",
)


class PluginManifestError(ValueError):
    """A manifest file is malformed, incomplete, or names an unknown category."""


@dataclass(frozen=True, slots=True)
class PluginManifest:
    """One plugin's parsed ``manifest.toml`` (ADR-0022's five documented fields)."""

    name: str
    version: str
    provider_type: ProviderCategory
    entry_point: str
    minimum_sdk_version: str


def parse_manifest(path: Path) -> PluginManifest:
    """Parse and validate ``path`` as a plugin manifest.

    Raises :class:`PluginManifestError` for a missing/unreadable file,
    malformed TOML, a missing required key, or an unrecognized
    ``provider_type``.
    """
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise PluginManifestError(f"{path}: could not read/parse TOML: {exc}") from exc

    missing = [key for key in _REQUIRED_KEYS if key not in raw]
    if missing:
        raise PluginManifestError(
            f"{path}: missing required key(s): {', '.join(missing)}"
        )

    try:
        provider_type = ProviderCategory(raw["provider_type"])
    except ValueError as exc:
        raise PluginManifestError(
            f"{path}: unknown provider_type {raw['provider_type']!r}"
        ) from exc

    return PluginManifest(
        name=str(raw["name"]),
        version=str(raw["version"]),
        provider_type=provider_type,
        entry_point=str(raw["entry_point"]),
        minimum_sdk_version=str(raw["minimum_sdk_version"]),
    )


def _parse_semver(value: str) -> tuple[int, int, int]:
    parts = value.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise PluginManifestError(f"invalid semantic version: {value!r}")
    major, minor, patch = (int(part) for part in parts)
    return (major, minor, patch)


def is_sdk_compatible(minimum_sdk_version: str) -> bool:
    """Return whether the running SDK satisfies ``minimum_sdk_version``.

    Compatible when ``PLUGIN_SDK_VERSION >= minimum_sdk_version`` under
    ordinary ``(major, minor, patch)`` tuple comparison. Raises
    :class:`PluginManifestError` if ``minimum_sdk_version`` itself is
    not a valid ``X.Y.Z`` string.
    """
    return _parse_semver(PLUGIN_SDK_VERSION) >= _parse_semver(minimum_sdk_version)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/unit/test_plugin_manifest.py -v`
Expected: PASS (10 tests)

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/providers/plugin_manifest.py backend/tests/unit/test_plugin_manifest.py`
Run: `uv run python -m mypy` (bare, canonical `backend.app`-only scope)
Expected: both clean, zero new errors.

- [ ] **Step 6: Commit**

```bash
git add backend/app/providers/plugin_manifest.py backend/tests/unit/test_plugin_manifest.py
git commit -m "feat: plugin manifest parsing and SDK-version compatibility (Phase 22)"
```

---

### Task 2: Plugin discovery and dynamic loading

**Files:**
- Create: `backend/app/providers/plugin_loader.py`
- Test: `backend/tests/unit/test_plugin_loader.py`

**Interfaces:**
- Consumes: everything Task 1 produces (`PluginManifest`, `PluginManifestError`, `PLUGIN_SDK_VERSION`, `parse_manifest`, `is_sdk_compatible`); `backend.app.providers.base.BaseProvider`; `backend.app.providers.registry.ProviderCategory`; `backend.app.providers.speech.SpeechProvider`; `backend.app.providers.translation.TranslationProvider`; `backend.app.providers.tts.TTSProvider`.
- Produces: `DiscoveredPlugin` (frozen dataclass: `plugin_dir: Path`, `manifest: PluginManifest | None`, `status: Literal["loaded", "failed"]`, `error: str | None`, `provider_class: type[BaseProvider] | None`), `default_discover_plugins(plugins_dir: Path) -> tuple[DiscoveredPlugin, ...]`. Task 3 and Task 6 both import `DiscoveredPlugin` and `default_discover_plugins`.

- [ ] **Step 1: Write the failing tests**

```python
"""Plugin discovery and dynamic loading tests (ADR-0022)."""

from pathlib import Path

from backend.app.providers.plugin_loader import default_discover_plugins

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
            status=ProviderStatus.OK, version="1.0.0", model="fixture", model_loaded=True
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest backend/tests/unit/test_plugin_loader.py -v`
Expected: FAIL/ERROR — `ModuleNotFoundError: No module named 'backend.app.providers.plugin_loader'`

- [ ] **Step 3: Write the implementation**

```python
"""Plugin discovery and dynamic loading (ADR-0022).

Scans a plugins directory for subdirectories that look like plugins (a
``manifest.toml`` plus a Python entry-point module), validates and
dynamically imports each one, and reports per-plugin success/failure —
never raising for a single bad plugin (ADR-0022's skip-and-continue
posture). Discovery is read-only: a missing ``plugins_dir`` yields
zero plugins rather than being created.
"""

import importlib.util
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from backend.app.providers.base import BaseProvider
from backend.app.providers.plugin_manifest import (
    PLUGIN_SDK_VERSION,
    PluginManifest,
    PluginManifestError,
    is_sdk_compatible,
    parse_manifest,
)
from backend.app.providers.registry import ProviderCategory
from backend.app.providers.speech import SpeechProvider
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.tts import TTSProvider

LOGGER = logging.getLogger(__name__)

_PLUGGABLE_CATEGORIES: dict[ProviderCategory, type[BaseProvider]] = {
    ProviderCategory.SPEECH: SpeechProvider,
    ProviderCategory.TRANSLATION: TranslationProvider,
    ProviderCategory.TTS: TTSProvider,
}


@dataclass(frozen=True, slots=True)
class DiscoveredPlugin:
    """One scanned plugin subdirectory's outcome."""

    plugin_dir: Path
    manifest: PluginManifest | None
    status: Literal["loaded", "failed"]
    error: str | None
    provider_class: type[BaseProvider] | None


def _load_entry_point(plugin_dir: Path, entry_point: str) -> type[BaseProvider]:
    module_name, _, class_name = entry_point.partition(":")
    if not module_name or not class_name:
        raise PluginManifestError(
            f'entry_point {entry_point!r} must be "module:ClassName"'
        )
    module_path = plugin_dir / f"{module_name}.py"
    if not module_path.is_file():
        raise PluginManifestError(f"entry_point module not found: {module_path}")

    spec = importlib.util.spec_from_file_location(
        f"_khmerdub_plugin_{plugin_dir.name}_{module_name}", module_path
    )
    if spec is None or spec.loader is None:
        raise PluginManifestError(f"could not load module spec for {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    try:
        resolved = getattr(module, class_name)
    except AttributeError as exc:
        raise PluginManifestError(f"{module_path}: no class named {class_name!r}") from exc
    if not isinstance(resolved, type) or not issubclass(resolved, BaseProvider):
        raise PluginManifestError(
            f"{module_path}:{class_name} is not a BaseProvider subclass"
        )
    return resolved


def _discover_one(plugin_dir: Path) -> DiscoveredPlugin:
    manifest_path = plugin_dir / "manifest.toml"
    try:
        manifest = parse_manifest(manifest_path)
        if manifest.provider_type not in _PLUGGABLE_CATEGORIES:
            raise PluginManifestError(
                f"provider_type {manifest.provider_type.value!r} is not "
                "plugin-loadable in this SDK version"
            )
        if not is_sdk_compatible(manifest.minimum_sdk_version):
            raise PluginManifestError(
                f"requires SDK >= {manifest.minimum_sdk_version}, running "
                f"SDK {PLUGIN_SDK_VERSION}"
            )
        provider_class = _load_entry_point(plugin_dir, manifest.entry_point)
        expected_base = _PLUGGABLE_CATEGORIES[manifest.provider_type]
        if not issubclass(provider_class, expected_base):
            raise PluginManifestError(
                f"{manifest.entry_point} does not implement {expected_base.__name__}"
            )
    except Exception as exc:  # a plugin's own error must never abort discovery
        LOGGER.warning("Plugin at %s failed to load: %s", plugin_dir, exc)
        return DiscoveredPlugin(
            plugin_dir=plugin_dir,
            manifest=None,
            status="failed",
            error=str(exc),
            provider_class=None,
        )

    return DiscoveredPlugin(
        plugin_dir=plugin_dir,
        manifest=manifest,
        status="loaded",
        error=None,
        provider_class=provider_class,
    )


@lru_cache(maxsize=None)
def default_discover_plugins(plugins_dir: Path) -> tuple[DiscoveredPlugin, ...]:
    """Discover every plugin under ``plugins_dir``, cached per-path.

    Cached by ``plugins_dir`` (not a bare no-arg cache) so distinct
    callers/tests with distinct directories never share a stale
    result — see ``backend/tests/conftest.py``'s
    ``_isolated_process_settings`` fixture for the class of bug a
    process-wide cache would otherwise reintroduce.
    """
    if not plugins_dir.is_dir():
        return ()
    return tuple(
        _discover_one(entry) for entry in sorted(plugins_dir.iterdir()) if entry.is_dir()
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/unit/test_plugin_loader.py -v`
Expected: PASS (12 tests)

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/providers/plugin_loader.py backend/tests/unit/test_plugin_loader.py`
Run: `uv run python -m mypy`
Expected: both clean, zero new errors.

- [ ] **Step 6: Commit**

```bash
git add backend/app/providers/plugin_loader.py backend/tests/unit/test_plugin_loader.py
git commit -m "feat: plugin discovery and dynamic loading (Phase 22)"
```

---

### Task 3: `enabled_plugins` setting and enabled-plugin resolution

**Files:**
- Modify: `backend/app/config/settings.py` (add field after the `mms_tts_device` line, ~line 112)
- Modify: `backend/app/config/settings_registry.py` (add `RegisteredSetting` entry)
- Modify: `backend/app/providers/plugin_loader.py` (add resolution logic)
- Test: `backend/tests/unit/test_plugin_loader.py` (extend)
- Test: `backend/tests/unit/test_settings_registry.py` (extend)

**Interfaces:**
- Consumes: `DiscoveredPlugin`, `PluginManifest` from Tasks 1–2; `backend.app.config.get_settings`.
- Produces: `Settings.enabled_plugins: str`; `parse_enabled_plugins(raw: str) -> tuple[str, ...]`; `PluginConfigurationError(Exception)`; `resolve_enabled_plugins(discovered: tuple[DiscoveredPlugin, ...], enabled: tuple[str, ...]) -> dict[ProviderCategory, DiscoveredPlugin]`; `validate_plugin_configuration(settings: Settings) -> None`. Task 4, 5, and 6 all import from this set.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/unit/test_plugin_loader.py`:

```python
import pytest

from backend.app.providers.plugin_loader import (
    PluginConfigurationError,
    parse_enabled_plugins,
    resolve_enabled_plugins,
)
from backend.app.providers.registry import ProviderCategory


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
```

Append to `backend/tests/unit/test_settings_registry.py` (match the existing file's style — read the file first to place this alongside the other `RegisteredSetting` round-trip tests):

```python
def test_enabled_plugins_is_registered_and_round_trips() -> None:
    assert is_registered("enabled_plugins")
    assert registered_type_name("enabled_plugins") == "str"
    assert default_value("enabled_plugins") == ""
    assert validate_value("enabled_plugins", "foo,bar") == "foo,bar"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest backend/tests/unit/test_plugin_loader.py backend/tests/unit/test_settings_registry.py -v`
Expected: FAIL — `ImportError`/`AttributeError` for `PluginConfigurationError`, `parse_enabled_plugins`, `resolve_enabled_plugins`; `AssertionError`/`KeyError` for the `enabled_plugins` settings-registry test.

- [ ] **Step 3: Write the implementation**

In `backend/app/config/settings.py`, insert immediately after the `mms_tts_device: str = "auto"` line (~line 112):

```python

    # Plugin System (ADR-0022): comma-separated names of discovered
    # plugins to actually activate. A plugin only replaces its
    # category's built-in provider once its manifest ``name`` appears
    # here — discovery alone never changes behavior. NOT a
    # ``tuple[str, ...]``: the settings-registry whitelist
    # (``settings_registry.py``) only supports ``bool | int | str``
    # fields; parsed via ``plugin_loader.parse_enabled_plugins``.
    enabled_plugins: str = ""
```

In `backend/app/config/settings_registry.py`, add to the `REGISTERED_SETTINGS` tuple (after the `preserve_intermediate_media` entry):

```python
    RegisteredSetting(key="enabled_plugins", requires_restart=True),
```

In `backend/app/providers/plugin_loader.py`, add to the existing top-level imports (`registry.py` already imports from `backend.app.config` at module level with no circular-import issue — `backend.app.config` does not depend on `backend.app.providers`):

```python
from backend.app.config import Settings
```

Then add (after the `DiscoveredPlugin` dataclass, before `_load_entry_point`):

```python
class PluginConfigurationError(Exception):
    """``enabled_plugins`` names more than one loaded plugin for one category."""


def parse_enabled_plugins(raw: str) -> tuple[str, ...]:
    """Parse ``Settings.enabled_plugins`` (comma-separated) into plugin names."""
    return tuple(name.strip() for name in raw.split(",") if name.strip())
```

And at the end of `backend/app/providers/plugin_loader.py`, add:

```python
def resolve_enabled_plugins(
    discovered: tuple[DiscoveredPlugin, ...], enabled: tuple[str, ...]
) -> dict[ProviderCategory, DiscoveredPlugin]:
    """Return the one enabled+loaded plugin per category, or raise.

    Raises :class:`PluginConfigurationError` when ``enabled`` names
    more than one successfully-loaded plugin for the same category —
    an unambiguous user configuration error, never silently resolved.
    A name in ``enabled`` with no matching loaded plugin is ignored
    (logged), matching ADR-0022's skip-and-continue posture — the
    read API (Task 6) is where that mismatch is surfaced for
    diagnosis.
    """
    by_name = {
        plugin.manifest.name: plugin
        for plugin in discovered
        if plugin.status == "loaded" and plugin.manifest is not None
    }
    resolved: dict[ProviderCategory, DiscoveredPlugin] = {}
    for name in enabled:
        plugin = by_name.get(name)
        if plugin is None or plugin.manifest is None:
            LOGGER.warning(
                "enabled_plugins names %r, but no successfully-loaded plugin "
                "with that name was discovered",
                name,
            )
            continue
        category = plugin.manifest.provider_type
        if category in resolved:
            raise PluginConfigurationError(
                f"enabled_plugins names more than one plugin for category "
                f"{category.value!r}: "
                f"{resolved[category].manifest.name!r} and {name!r}"  # type: ignore[union-attr]
            )
        resolved[category] = plugin
    return resolved


def validate_plugin_configuration(settings: Settings) -> None:
    """Raise :class:`PluginConfigurationError` if ``settings`` is self-contradictory.

    Called once at app startup (``main.py``'s lifespan, passing the
    same ``Settings`` instance the rest of that lifespan already uses)
    so a real category conflict fails at boot rather than surfacing
    lazily on the first request that builds the provider registry.
    Takes ``settings`` explicitly — unlike ``default_provider_
    registry()``, which reads the bare process-wide ``get_settings()``
    per the codebase's existing, unchanged pattern (``engine.py:64``)
    — specifically so a test can pass its own isolated ``Settings``
    without needing to monkeypatch a module-level cache.
    """
    discovered = default_discover_plugins(settings.data_directory / "plugins")
    resolve_enabled_plugins(discovered, parse_enabled_plugins(settings.enabled_plugins))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/unit/test_plugin_loader.py backend/tests/unit/test_settings_registry.py -v`
Expected: PASS (all tests, existing + new)

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/config/settings.py backend/app/config/settings_registry.py backend/app/providers/plugin_loader.py backend/tests/unit/test_plugin_loader.py backend/tests/unit/test_settings_registry.py`
Run: `uv run python -m mypy`
Run: `uv run pytest -q` (full backend suite — confirms `enabled_plugins` defaulting to `""` changes nothing for any existing test)
Expected: all clean, zero new errors, full suite green.

- [ ] **Step 6: Commit**

```bash
git add backend/app/config/settings.py backend/app/config/settings_registry.py backend/app/providers/plugin_loader.py backend/tests/unit/test_plugin_loader.py backend/tests/unit/test_settings_registry.py
git commit -m "feat: enabled_plugins setting and plugin-activation resolution (Phase 22)"
```

---

### Task 4: Registry integration — plugins substitute built-in providers

**Files:**
- Modify: `backend/app/providers/registry.py`
- Test: `backend/tests/unit/test_provider_registry.py` (extend)

**Interfaces:**
- Consumes: `default_discover_plugins`, `parse_enabled_plugins`, `resolve_enabled_plugins` from Tasks 2–3.
- Produces: `default_provider_registry()` now plugin-aware (same signature, same return type — no interface change for existing callers in `engine.py`/`system.py`/`providers.py`).

- [ ] **Step 1: Write the failing tests**

Read `backend/tests/unit/test_provider_registry.py` first (shown in full above — 76 lines) to match its existing style, then append:

```python
from pathlib import Path

from backend.app.providers.plugin_loader import PluginConfigurationError
from backend.app.providers.registry import default_provider_registry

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
            status=ProviderStatus.OK, version="1.0.0", model="fixture", model_loaded=True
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
    _write_translation_plugin(plugins_dir, "fixture-translator", "FixtureTranslationProvider")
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
    _write_translation_plugin(plugins_dir, "fixture-translator", "FixtureTranslationProvider")
    fake_settings = Settings(data_directory=tmp_path, enabled_plugins="fixture-translator")
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    registry = default_provider_registry()

    provider = registry.get_translation()
    assert provider.__class__.__name__ == "FixtureTranslationProvider"
    assert isinstance(registry.get_speech(), FasterWhisperProvider)  # untouched category


async def test_the_substituted_plugin_provider_actually_translates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend.app.config import Settings

    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "fixture-translator", "FixtureTranslationProvider")
    fake_settings = Settings(data_directory=tmp_path, enabled_plugins="fixture-translator")
    monkeypatch.setattr(
        "backend.app.providers.registry.get_settings", lambda: fake_settings
    )

    registry = default_provider_registry()
    result = await registry.get_translation().translate("hello")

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
```

Mark the async test with `pytest.mark.asyncio` if this project's pytest config requires the explicit marker — check `pyproject.toml`'s `[tool.pytest.ini_options]` for `asyncio_mode`; if it's already `"auto"` (as every other `async def test_...` in this codebase relies on), no marker is needed.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest backend/tests/unit/test_provider_registry.py -v`
Expected: FAIL — plugin-aware substitution doesn't exist yet, so the "enabled" tests assert `OllamaTranslationProvider`/`FixtureTranslationProvider` mismatches or `PluginConfigurationError` is never raised.

- [ ] **Step 3: Write the implementation**

In `backend/app/providers/registry.py`, update the module docstring (remove the now-resolved "no manifests, no plugin discovery, no hot-swap — Phases 18/21" claim):

```python
"""Provider registry: resolves a category to its configured provider.

A plain in-code registry (ADR-0011) that Phase 22 (ADR-0022) extends
with plugin substitution: ``default_provider_registry()`` still
hardcodes the four built-in providers first, then replaces a
category's provider with a discovered, enabled plugin's if one is
configured. Application code requests the category interface from the
registry, never a concrete class (part 08), so this substitution is
invisible to every caller.
"""
```

Add imports (with the existing imports):

```python
from backend.app.providers.plugin_loader import (
    default_discover_plugins,
    parse_enabled_plugins,
    resolve_enabled_plugins,
)
```

Change `default_provider_registry()`'s final lines (after the existing four `registry.register(...)` calls, before `return registry`):

```python
    discovered = default_discover_plugins(settings.data_directory / "plugins")
    enabled = parse_enabled_plugins(settings.enabled_plugins)
    for category, plugin in resolve_enabled_plugins(discovered, enabled).items():
        if plugin.provider_class is None:  # unreachable for status="loaded", kept for mypy
            continue
        registry.register(category, plugin.provider_class())
    return registry
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/unit/test_provider_registry.py -v`
Expected: PASS (all tests, existing + new)

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/providers/registry.py backend/tests/unit/test_provider_registry.py`
Run: `uv run python -m mypy`
Run: `uv run pytest -q`
Expected: all clean, zero new errors, full suite green.

- [ ] **Step 6: Commit**

```bash
git add backend/app/providers/registry.py backend/tests/unit/test_provider_registry.py
git commit -m "feat: registry substitutes enabled plugins for their category (Phase 22)"
```

---

### Task 5: Boot-time configuration validation

**Files:**
- Modify: `backend/app/main.py`
- Test: `backend/tests/integration/test_plugins_api.py` (new file — this task creates it with one test; Task 6 extends it with the read-endpoint tests)

**Interfaces:**
- Consumes: `validate_plugin_configuration` from Task 3.
- Produces: no new public interface — this task wires an existing function into the app lifespan.

- [ ] **Step 1: Write the failing test**

```python
"""Plugin system API and startup-validation tests (ADR-0022)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.providers.plugin_loader import PluginConfigurationError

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
            status=ProviderStatus.OK, version="1.0.0", model="fixture", model_loaded=True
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


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


async def test_startup_raises_on_conflicting_enabled_plugins(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "translator-one", "TranslatorOne")
    _write_translation_plugin(plugins_dir, "translator-two", "TranslatorTwo")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="translator-one,translator-two",
    )

    with pytest.raises(PluginConfigurationError):
        async with _client(settings):
            pass
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest backend/tests/integration/test_plugins_api.py -v`
Expected: FAIL — the app currently starts successfully regardless of `enabled_plugins`, so no exception is raised and `pytest.raises` fails the test.

- [ ] **Step 3: Write the implementation**

In `backend/app/main.py`, add to the imports:

```python
from backend.app.providers.plugin_loader import validate_plugin_configuration
```

In the `lifespan` function, add the call right after `apply_settings_overrides(app_settings)` and before `initialize_queue_engine(app_settings)`:

```python
            initialize_database(app_settings)
            apply_settings_overrides(app_settings)
            validate_plugin_configuration(app_settings)
            initialize_queue_engine(app_settings)
```

`validate_plugin_configuration` (Task 3) takes `settings` as an explicit parameter rather than reading the bare process-wide `get_settings()` — unlike `default_provider_registry()` (Task 4), which does still read `get_settings()` internally, matching the codebase's existing, unchanged pattern (`engine.py:64`). Passing `app_settings` explicitly here means the Step 1 test's own `Settings(...)` (with its `tmp_path`-based `data_directory` and conflicting `enabled_plugins`) is exactly what the boot check validates — `create_app(settings=...)` sets `app_settings = settings or get_settings()`, so when a `Settings` is passed in (as the test does), `app_settings` *is* that object, no caching or monkeypatching involved.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/integration/test_plugins_api.py -v`
Expected: PASS

Run: `uv run pytest -q` (full suite — confirms no other test's app startup now fails due to a stray real `enabled_plugins` value)
Expected: PASS, same count as before plus this task's new test(s).

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/main.py backend/tests/integration/test_plugins_api.py`
Run: `uv run python -m mypy`
Expected: both clean, zero new errors.

- [ ] **Step 6: Commit**

```bash
git add backend/app/main.py backend/tests/integration/test_plugins_api.py
git commit -m "feat: validate plugin configuration at app startup (Phase 22)"
```

---

### Task 6: `GET /api/v1/plugins` read endpoint

**Files:**
- Create: `backend/app/api/v1/plugins.py`
- Modify: `backend/app/api/router.py`
- Test: `backend/tests/integration/test_plugins_api.py` (extend — the file Task 5 created)

**Interfaces:**
- Consumes: `DiscoveredPlugin`, `default_discover_plugins`, `parse_enabled_plugins` (Tasks 2–3); `backend.app.api.schemas.SuccessResponse`; `backend.app.config.Settings`/`get_settings`.
- Produces: `GET /api/v1/plugins` — `SuccessResponse[list[PluginData]]`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/integration/test_plugins_api.py`:

```python
async def test_list_plugins_reports_a_loaded_and_enabled_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "fixture-translator", "FixtureTranslationProvider")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="fixture-translator",
    )

    async with _client(settings) as client:
        response = await client.get("/api/v1/plugins")

    assert response.status_code == 200
    body = response.json()["data"]
    assert len(body) == 1
    assert body[0]["name"] == "fixture-translator"
    assert body[0]["provider_type"] == "translation"
    assert body[0]["status"] == "loaded"
    assert body[0]["enabled"] is True
    assert body[0]["error"] is None


async def test_list_plugins_reports_a_loaded_but_disabled_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "fixture-translator", "FixtureTranslationProvider")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="",
    )

    async with _client(settings) as client:
        response = await client.get("/api/v1/plugins")

    body = response.json()["data"]
    assert body[0]["status"] == "disabled"
    assert body[0]["enabled"] is False


async def test_list_plugins_reports_a_failed_plugin_with_its_reason(
    tmp_path: Path,
) -> None:
    plugins_dir = tmp_path / "plugins"
    plugin_dir = plugins_dir / "bad-manifest"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.toml").write_text("not [ valid toml", encoding="utf-8")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
    )

    async with _client(settings) as client:
        response = await client.get("/api/v1/plugins")

    body = response.json()["data"]
    assert body[0]["name"] == "bad-manifest"
    assert body[0]["status"] == "failed"
    assert body[0]["provider_type"] is None
    assert body[0]["error"] is not None


async def test_list_plugins_returns_empty_list_when_no_plugins_directory(
    tmp_path: Path,
) -> None:
    settings = Settings(
        environment="test", log_directory=tmp_path / "logs", data_directory=tmp_path
    )

    async with _client(settings) as client:
        response = await client.get("/api/v1/plugins")

    assert response.json()["data"] == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest backend/tests/integration/test_plugins_api.py -v`
Expected: FAIL — `404 Not Found` (no `/api/v1/plugins` route registered yet).

- [ ] **Step 3: Write the implementation**

Create `backend/app/api/v1/plugins.py`:

```python
"""Plugin discovery read endpoint (ADR-0022).

Read-only: ``GET /plugins`` reports every discovered plugin's identity
and load status. Enabling a plugin is a ``Settings.enabled_plugins``
change via the existing Phase 19 settings API, not a mutation here.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.app.api.schemas import SuccessResponse
from backend.app.config import Settings, get_settings
from backend.app.providers.plugin_loader import (
    DiscoveredPlugin,
    default_discover_plugins,
    parse_enabled_plugins,
)
from backend.app.providers.registry import ProviderCategory

router = APIRouter(prefix="/plugins", tags=["plugins"])


class PluginData(BaseModel):
    """One discovered plugin's identity and load status."""

    name: str
    version: str | None
    provider_type: ProviderCategory | None
    status: str
    error: str | None
    enabled: bool


def _to_data(plugin: DiscoveredPlugin, enabled_names: tuple[str, ...]) -> PluginData:
    manifest = plugin.manifest
    name = manifest.name if manifest is not None else plugin.plugin_dir.name
    is_enabled = manifest is not None and manifest.name in enabled_names
    reported_status = (
        "disabled" if plugin.status == "loaded" and not is_enabled else plugin.status
    )
    return PluginData(
        name=name,
        version=manifest.version if manifest is not None else None,
        provider_type=manifest.provider_type if manifest is not None else None,
        status=reported_status,
        error=plugin.error,
        enabled=is_enabled,
    )


@router.get(
    "",
    response_model=SuccessResponse[list[PluginData]],
    summary="List every discovered plugin and its load status",
)
def list_plugins(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[list[PluginData]]:
    """Return every plugin found under ``<data_directory>/plugins/``."""
    discovered = default_discover_plugins(settings.data_directory / "plugins")
    enabled_names = parse_enabled_plugins(settings.enabled_plugins)
    return SuccessResponse(data=[_to_data(plugin, enabled_names) for plugin in discovered])
```

In `backend/app/api/router.py`, add the import and registration:

```python
from backend.app.api.v1.plugins import router as plugins_router
```

```python
api_router.include_router(plugins_router)
```

(Add both alongside the existing alphabetically-ish grouped imports/registrations — place `plugins_router` after `jobs_router`/before `projects_router` or wherever keeps the existing list's ordering convention consistent; check the current file before inserting.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest backend/tests/integration/test_plugins_api.py -v`
Expected: PASS (all tests in the file, Task 5's + Task 6's)

- [ ] **Step 5: Quality gates for this task**

Run: `uv run --extra dev python -m ruff check backend/app/api/v1/plugins.py backend/app/api/router.py backend/tests/integration/test_plugins_api.py`
Run: `uv run python -m mypy`
Run: `uv run pytest -q`
Expected: all clean, zero new errors, full suite green.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/v1/plugins.py backend/app/api/router.py backend/tests/integration/test_plugins_api.py
git commit -m "feat: GET /api/v1/plugins read endpoint (Phase 22)"
```

---

### Task 7: Package exports, stale docstrings, full-suite regression

**Files:**
- Modify: `backend/app/providers/__init__.py`
- Modify: `backend/app/providers/base.py` (docstring only)

**Interfaces:**
- Consumes: everything from Tasks 1–6.
- Produces: `backend.app.providers` re-exports the new plugin-system public symbols, matching how every other provider-layer symbol is already exposed.

- [ ] **Step 1: Update `backend/app/providers/base.py`'s stale docstring**

The module docstring currently reads (lines 3-4): `"the minimal core of part 18's BaseProvider sketch (ADR-0011: no manifests, no discovery, no SDK versioning — Phases 18/21)."` Update it:

```python
"""Common provider contract shared by every provider category (parts 08, 18).

Every provider is an async engine: the stage workers that consume providers run
inside the Phase 6 async scheduler, so blocking work belongs behind
``asyncio.to_thread`` inside the implementation, never on the caller.
Manifests, discovery, and SDK versioning are Phase 22's plugin layer
(ADR-0022), built on top of this contract without changing it.
"""
```

- [ ] **Step 2: Update `backend/app/providers/__init__.py`**

Update the module docstring (currently claims manifests/discovery/SDK versioning are still deferred):

```python
"""Provider abstraction layer (part 08; part 03 `providers/`; ADR-0011).

The parts 08/18 provider SDK: category interface contracts, typed
result models, provider exceptions, a plain in-code registry
(``ProviderRegistry``), and Phase 22's plugin layer (ADR-0022) —
filesystem-discovered manifests, SDK-version compatibility, and
explicit opt-in activation for third-party Speech/Translation/TTS
providers.
"""
```

Add imports (alongside the existing ones, alphabetically):

```python
from backend.app.providers.plugin_loader import (
    DiscoveredPlugin,
    PluginConfigurationError,
    default_discover_plugins,
    parse_enabled_plugins,
    resolve_enabled_plugins,
    validate_plugin_configuration,
)
from backend.app.providers.plugin_manifest import (
    PLUGIN_SDK_VERSION,
    PluginManifest,
    PluginManifestError,
    is_sdk_compatible,
    parse_manifest,
)
```

Add to `__all__` (alphabetically, matching the existing list's ordering):

```python
    "PLUGIN_SDK_VERSION",
    "DiscoveredPlugin",
    "PluginConfigurationError",
    "PluginManifest",
    "PluginManifestError",
    "default_discover_plugins",
    "is_sdk_compatible",
    "parse_enabled_plugins",
    "parse_manifest",
    "resolve_enabled_plugins",
    "validate_plugin_configuration",
```

(Merge these into the existing sorted `__all__` list in the correct alphabetical positions rather than appending as a separate block — read the current file first.)

- [ ] **Step 3: Run the full backend quality gate**

Run: `uv run --extra dev python -m ruff check .`
Run: `uv run python -m mypy`
Run: `uv run pytest -q`
Expected: `ruff` clean, `mypy` zero new errors (bare, canonical `backend.app`-only scope), full `pytest` suite green (595 + this phase's new tests — count the new tests added across Tasks 1–6 and confirm the total).

- [ ] **Step 4: Run it twice**

Given this phase's `@lru_cache`-based caching and the process-wide `get_settings()` interactions flagged in Tasks 3 and 5, run the full suite a second time to rule out order-dependent flakiness before considering this phase done:

Run: `uv run pytest -q`
Expected: identical PASS count both runs.

- [ ] **Step 5: Commit**

```bash
git add backend/app/providers/__init__.py backend/app/providers/base.py
git commit -m "docs: update provider-package docstrings and exports for Phase 22"
```

---

## Explicitly deferred (not this plan — recorded in ADR-0022)

* Diarization plugin support.
* Any frontend/Settings-tab UI.
* Runtime permission enforcement / sandboxing.
* Plugin signing, marketplace, remote plugins.
* Timeline extensions, custom exporters, workflow automation.
* Passing plugin-specific configuration through the manifest (a plugin needing config reads `get_settings()` directly, or environment variables, itself) — not previously called out in the ADR; record as a TASKS.md Low Priority follow-up at phase closure if a real plugin author need surfaces it later.
