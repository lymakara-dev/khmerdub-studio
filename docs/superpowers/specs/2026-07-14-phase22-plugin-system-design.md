# Phase 22 — Plugin System: Design

Date: 2026-07-14
Status: Approved (brainstormed with user via `AskUserQuestion`, all scope calls confirmed individually)

## Purpose

Implement "Plugin SDK Roadmap Version 1" (`docs/engineering/16-deployment-roadmap.md:208-215`):
let third-party code provide Speech, Translation, and TTS providers that
register through the existing `ProviderRegistry`
(`backend/app/providers/registry.py`) via a manifest, without touching core
code. `registry.py`'s own module docstring has cited "ADR-0011: no
manifests, no plugin discovery, no hot-swap — Phases 18/21" since Phase 8;
neither of those phases delivered it, so Phase 22 is where it lands.

Diarization, Timeline extensions, custom exporters, workflow automation,
a marketplace, plugin signing, and remote plugins are all explicitly
out of scope — they belong to SDK v1's untouched fourth category or to
the handbook's own v2/v3 roadmap steps, not this phase.

## Architecture

A plugin loader sits on top of the existing single-slot
`ProviderRegistry` without changing its shape (`register()` remains
"register or replace" per-category). At process startup the loader
scans `<data_directory>/plugins/` (a subdirectory of the existing
`Settings.data_directory`; not created by the scan itself — a missing
directory simply yields zero discovered plugins).
Each subdirectory under it is one plugin: a `manifest.toml` with five
fields (`name`, `version`, `provider_type`, `entry_point`,
`minimum_sdk_version`) plus the plugin's own Python module(s).

For each discovered plugin the loader:

1. Parses `manifest.toml`; malformed TOML or an unrecognized
   `provider_type` is a validation failure for that plugin only.
2. Checks `minimum_sdk_version` against a new `PLUGIN_SDK_VERSION`
   constant (tuple-based comparison, no new dependency — the version
   format is fully internal and controlled).
3. Dynamically imports `entry_point` (`"module:ClassName"`, module
   path relative to the plugin's own folder) via
   `importlib.util.spec_from_file_location` — no `sys.path` mutation,
   no pip install required.
4. Verifies the resolved class subclasses the right category ABC
   (`SpeechProvider` / `TranslationProvider` / `TTSProvider`).

Discovery runs once per process — `default_discover_plugins()` is
`@lru_cache(maxsize=1)`, mirroring `get_settings()`'s own caching — not
per-request, even though `default_provider_registry()` (which consumes
it) is called fresh on every request plus two direct call sites
(`engine.py`, `system.py`).

A discovered, validated plugin only actually takes effect if its name
also appears in a new whitelisted setting, `Settings.enabled_plugins`
(`requires_restart=True`, same pattern as every other provider-facing
setting since Phase 19). `default_provider_registry()` builds the
registry exactly as it does today (four hardcoded providers), then for
SPEECH/TRANSLATION/TTS checks whether an enabled, successfully-loaded
plugin targets that category — if so, the plugin's instantiated
provider replaces the hardcoded default for that category; otherwise
behavior is byte-for-byte unchanged from before this phase. Two
enabled plugins targeting the same category is a hard configuration
error (`PluginConfigurationError`), checked once at app startup
(`main.py` lifespan, alongside the existing `run_startup_recovery()`
call) so it fails at boot, not on first pipeline run.

No sandboxing, no permission enforcement, no signing (all explicitly
deferred by the handbook's own "Future versions may support plugin
signing" — `docs/engineering/15-security-performance.md:107`, and the
v3 roadmap step). A loaded plugin is trusted, in-process Python at the
same trust level as any other dependency already in the venv — this is
a local desktop app, and the user chose to drop the plugin folder in
themselves. No frontend/IPC surface this phase (mirrors Phase 15's
backend-only precedent) — visibility is a single new read endpoint.

## Components

- **`backend/app/providers/plugin_manifest.py`** (new) —
  `PluginManifest` (frozen dataclass: `name: str`, `version: str`,
  `provider_type: ProviderCategory`, `entry_point: str`,
  `minimum_sdk_version: str`) + `parse_manifest(path: Path) ->
  PluginManifest`, raising `PluginManifestError` (new, `ValueError`
  subclass) on malformed TOML or an unknown `provider_type`. Also
  defines `PLUGIN_SDK_VERSION = "1.0.0"` and
  `is_sdk_compatible(minimum_sdk_version: str) -> bool` (simple
  `(major, minor, patch)` tuple comparison).

- **`backend/app/providers/plugin_loader.py`** (new) —
  `DiscoveredPlugin` (frozen dataclass: `manifest: PluginManifest |
  None`, `plugin_dir: Path`, `status: Literal["loaded", "failed"]`,
  `error: str | None`, `provider_class: type[BaseProvider] | None`).
  `discover_plugins(plugins_dir: Path) -> tuple[DiscoveredPlugin,
  ...]` scans every subdirectory, validates, imports, and ABC-checks
  each one, catching *all* per-plugin errors (manifest, version,
  import, interface-mismatch) into `status="failed"` + a
  human-readable `error` string — this function itself never raises
  for a single bad plugin, and logs a warning per failure.
  `default_discover_plugins(plugins_dir: Path) -> tuple[DiscoveredPlugin,
  ...]` is `@lru_cache(maxsize=None)`, keyed by `plugins_dir` itself
  (not no-arg) — a bare no-arg `@lru_cache(maxsize=1)` would cache the
  *first* caller's result for the rest of the process, silently
  serving stale data to every other test's own isolated `tmp_path`
  data directory (`backend/tests/conftest.py`'s existing
  `_isolated_process_settings` fixture exists to prevent exactly this
  class of bug for direct `get_settings()` callers; keying by path
  sidesteps needing to extend that fixture at all). Callers pass
  `get_settings().data_directory / "plugins"`; the directory is
  **not** created if absent — a missing directory simply yields zero
  discovered plugins, since creating an empty directory as a side
  effect of a read-only discovery scan has no benefit and only adds
  filesystem-write risk to a path every test process resolves.

- **`backend/app/providers/registry.py`** (modified) —
  `default_provider_registry()` gains a resolution step: build
  `enabled_by_category: dict[ProviderCategory, DiscoveredPlugin]` from
  `default_discover_plugins()` filtered to `status="loaded"` and
  `manifest.name in parse_enabled_plugins(settings.enabled_plugins)`;
  raise
  `PluginConfigurationError` (new, same file) if any category maps to
  more than one enabled plugin; otherwise substitute the plugin's
  instantiated `provider_class` for that category's hardcoded
  registration.

- **`backend/app/config/settings.py`** (modified) — new
  `enabled_plugins: str = ""` field — a comma-separated list of plugin
  names, not a `tuple[str, ...]`: `settings_registry.py`'s
  `validate_value`/`serialize_value`/`registered_type_name` (Phase 19)
  only support `bool | int | str` fields, and widening that whitelist
  mechanism to a fourth type is out of this phase's scope. Parsed via
  a small `parse_enabled_plugins(raw: str) -> tuple[str, ...]` helper
  (splits on `,`, strips whitespace, drops empties) called at every
  consumption site.

- **`backend/app/config/settings_registry.py`** (modified) — new
  `RegisteredSetting(key="enabled_plugins", requires_restart=True)`
  entry.

- **`backend/app/api/v1/plugins.py`** (new router, registered
  alongside the existing `v1` routers) — `GET /api/v1/plugins` returns
  each discovered plugin's `name` / `version` / `provider_type` /
  `status` (`"loaded"` / `"failed"` / `"disabled"` — `"disabled"` means
  validated fine but not present in `enabled_plugins`) / `error` /
  `enabled: bool`. Read-only — enabling a plugin is a `Settings` change
  via the existing Phase 19 settings API, not a new mutation endpoint.

- **`backend/app/main.py`** (modified) — lifespan startup calls
  `default_discover_plugins()` and the same ambiguous-category check
  used by the registry, so a real conflict is caught at boot
  (alongside the existing `run_startup_recovery()` call) rather than
  surfacing lazily on the first request that needs a provider.

## Data flow & error handling

**Boot:** lifespan → `default_discover_plugins()` scans `plugins/`,
producing the full discovered list (loaded + failed, cached for the
process lifetime) → ambiguous-category check against
`parse_enabled_plugins(settings.enabled_plugins)`; a real conflict raises
`PluginConfigurationError` and the app refuses to start — this is the
one case that is *not* skip-and-continue, because it's a user-fixable
configuration contradiction, not a flaky third-party plugin. Per-plugin
failures (bad TOML, incompatible `minimum_sdk_version`, import error,
class doesn't implement the category ABC) never propagate past
`discover_plugins()` — each is captured as `status="failed"` plus an
`error` string, and the app boots normally on built-in providers only.

**Runtime:** every `default_provider_registry()` call (the per-request
FastAPI dependency plus the two direct call sites) reuses the cached
discovery result and the cached `Settings` — no re-scanning, no
re-import on the hot path, only cheap instantiation, matching how the
four built-in providers already behave today.

**Visibility:** `GET /api/v1/plugins` is the only surface this phase —
a user who dropped a broken plugin into the folder can see *why* it
didn't take effect without reading server logs, though a warning is
also logged per failed plugin at discovery time.

## Testing

- **Unit** — `plugin_manifest.py`: valid/invalid TOML parsing,
  version-compatibility edge cases (equal, older, newer, malformed
  version strings). `plugin_loader.py`: discovery against
  temp-directory fixtures covering valid plugin, malformed manifest,
  wrong-ABC class, incompatible `minimum_sdk_version`, and import
  error — all pure, no real ML providers involved.
- **Integration** — `default_provider_registry()` with a fixture
  plugin enabled via a `Settings` override, confirming it's substituted
  for the correct category and that two enabled plugins targeting the
  same category raises `PluginConfigurationError`. `GET
  /api/v1/plugins` via `TestClient` against fixture plugin directories
  covering the loaded/failed/disabled statuses. Startup-lifespan test
  confirming a real category conflict prevents the app from starting.
- **End-to-end-ish** — one test builds a real minimal fixture plugin
  (a tiny `TranslationProvider` subclass in a temp directory with a
  real `manifest.toml`) and proves it round-trips through
  discovery → registry substitution → an actual `.translate()` call,
  so at least one test exercises the real dynamic-import path rather
  than mocking `importlib` away entirely.

## Explicitly deferred (not this phase)

- Diarization plugin support (handbook's v1 list only names
  Speech/Translation/TTS).
- Any frontend/Settings-tab UI for browsing or enabling plugins
  (backend + read API only; enabling remains a raw `Settings` value
  via the existing settings API).
- Runtime permission enforcement / sandboxing beyond manifest
  validation and the version-compatibility gate.
- Plugin signing, a plugin marketplace, remote plugins (handbook v3).
- Timeline extensions, custom exporters, workflow automation
  (handbook v2).
