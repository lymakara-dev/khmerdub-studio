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
from functools import cache
from pathlib import Path
from typing import Literal

from backend.app.config import Settings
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
    ProviderCategory.SPEECH: SpeechProvider,  # type: ignore[type-abstract]
    ProviderCategory.TRANSLATION: TranslationProvider,  # type: ignore[type-abstract]
    ProviderCategory.TTS: TTSProvider,  # type: ignore[type-abstract]
}


@dataclass(frozen=True, slots=True)
class DiscoveredPlugin:
    """One scanned plugin subdirectory's outcome."""

    plugin_dir: Path
    manifest: PluginManifest | None
    status: Literal["loaded", "failed"]
    error: str | None
    provider_class: type[BaseProvider] | None


class PluginConfigurationError(Exception):
    """``enabled_plugins`` names more than one loaded plugin for one category."""


def parse_enabled_plugins(raw: str) -> tuple[str, ...]:
    """Parse ``Settings.enabled_plugins`` (comma-separated) into plugin names."""
    return tuple(name.strip() for name in raw.split(",") if name.strip())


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
        raise PluginManifestError(
            f"{module_path}: no class named {class_name!r}"
        ) from exc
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


@cache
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
        _discover_one(entry)
        for entry in sorted(plugins_dir.iterdir())
        if entry.is_dir()
    )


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
