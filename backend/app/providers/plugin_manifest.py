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
