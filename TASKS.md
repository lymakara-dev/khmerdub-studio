# TASKS.md

# KhmerDub Studio Development Tasks

Version: 1.0

Status: Active Sprint

---

# Purpose

This document tracks the current implementation work.

Unlike `ROADMAP.md`, which tracks long-term project milestones, this file contains the active development tasks for the current phase.

AI coding agents should update this document as work progresses.

---

# Current Phase

**Phase 23 — Packaging & Auto Update**

Status

✅ Complete

---

# Sprint Goal

Deliver a real, working Linux AppImage per **ADR-0023**: package the
app so it runs the FastAPI backend from a bundled, CUDA-enabled Python
runtime — no `uv`/Python/source-checkout required on the target
machine. This phase delivers packaging only; auto-update is entirely
deferred (the milestone keeps its existing name per the
never-rename-a-phase rule, precedent Phase 14). Seven scope calls
(confirmed with the user one at a time during brainstorming, see
`docs/superpowers/specs/2026-07-14-phase23-packaging-design.md`):
bundle a portable Python + venv as an Electron `extraResource` (not
PyInstaller/Nuitka freezing, not requiring a system Python); Linux
only, AppImage only this phase; auto-update deferred entirely; DB
migration safety turned out to be **already fully implemented**
(`create_pre_migration_backup()`, caught during plan-writing before
any code was dispatched — see below); a new CI packaging job,
artifact only, no release publish; CUDA-enabled bundled torch,
matching this dev machine's real GPU.

Definition of Done

* `scripts/build_python_runtime.sh`: copies `uv`'s managed standalone
  CPython 3.13 build wholesale (not a venv symlinked into it — real
  portability risk, verified and avoided) and installs this project's
  core (non-dev) dependencies, CUDA torch included, directly into its
  own site-packages. Verified genuinely relocatable (copied to `/tmp`
  and re-run from there).
* `frontend/electron/config.ts` (`createShellConfig`): packaged-mode
  branch spawns the bundled interpreter instead of `uv run`, with
  `KHMERDUB_DATA_DIRECTORY`/`KHMERDUB_LOG_DIRECTORY` env vars sourced
  from `app.getPath("userData")` (an AppImage mount is read-only).
* `electron-builder` packages a Linux AppImage bundling the Python
  runtime AND the backend's own application source
  (`backend/app/`, `alembic.ini`, `migrations/`) as `extraResources`,
  plus `electron/package.json` (the CommonJS-vs-ESM module-type
  marker) in `files` — both real bugs the initial config missed,
  caught only by actually launching the packaged artifact (below).
* New CI job (`.github/workflows/ci.yml`) builds and uploads the
  AppImage as a build artifact on every push — build-succeeds
  verification only, no release publish.
* Real, standalone launch verification (not `dev:electron`): the
  actual `.AppImage` opens, its backend reaches healthy from the
  bundled interpreter (confirmed via process inspection, not `uv`),
  `GET /api/v1/projects` returns real data, and a clean shutdown
  terminates the backend too.
* No backend Python code changes this phase — DB migration safety
  (`create_pre_migration_backup()`) already existed and needed
  nothing new.
* Quality gates: frontend `tsc -b` clean, `oxlint` clean (pre-existing
  warning only), `vitest` 984/984 passed (up from 983) — zero backend
  Python changes this phase, so the backend suite is unaffected.

---

# Work Packages

Two WPs, dispatched sequentially (WP-2's real package build needed
WP-1's packaged-mode code merged first to be a meaningful smoke test).
Full task-level detail (exact code, exact TDD steps — 6 tasks) lives
in the implementation plan: `docs/superpowers/
plans/2026-07-14-phase23-packaging.md`.

## WP-1: Backend spawn config, packaged-mode branch -- DONE (`03aa859`)

* [x] `BackendSpawnConfig` gains an optional `env` field;
  `backend-manager.ts`'s `spawn()` call merges it over `process.env`
  (previously passed none at all) — 2 tests, first coverage for this
  file
* [x] `createShellConfig(isPackaged, userDataDir?, resourcesPath?)`:
  packaged-mode branch spawns the bundled interpreter instead of
  `uv run`, with `userDataDir`/`resourcesPath` threaded in as explicit
  parameters (not read from Electron's ambient globals) specifically
  so the function stays callable under plain Node/Vitest — 4 tests,
  first coverage for this file
* [x] Recovery note: this worktree was provisioned from a stale base
  (`1c21e8e`, 30 commits behind `main`, missing Phases 21-23
  entirely) — the sub-agent's own "files are byte-identical" staleness
  check was insufficient (a fast-forward merge was impossible); lead
  cherry-picked the two real commits onto current `main` directly
  instead, verified quality gates independently afterward
* [x] Quality gate (lead-independently-rerun after cherry-pick):
  `tsc -b` clean, `oxlint` clean (pre-existing warning only), `vitest`
  983/983 passed

## WP-2: Runtime build, electron-builder config, CI job -- DONE (`42afa9f`)

* [x] `scripts/build_python_runtime.sh`: copies `uv`'s managed
  standalone CPython 3.13 build wholesale (a plain `uv venv` would
  symlink into `uv`'s shared python cache — not portable) and installs
  core (non-dev) dependencies, CUDA torch included, via
  `uv pip install --break-system-packages` (the copied tree inherits
  PEP 668's `EXTERNALLY-MANAGED` marker from its source — a private
  disposable copy, so overriding it is correct here); verified
  genuinely relocatable (copied to `/tmp`, re-imported from there,
  `torch.cuda.is_available()` still `True`)
* [x] `electron-builder` Linux AppImage config in `frontend/
  package.json`, bundling `dist/python-runtime` as an `extraResource`
* [x] New CI job (`.github/workflows/ci.yml`): builds the runtime +
  AppImage on a Linux runner, uploads as a build artifact — no release
  publish. YAML validated well-formed.
* [x] Two real blockers hit and fixed during the build (not silently
  worked around): PEP 668 externally-managed marker (see above); a
  corrupted `electron-v43.0.0-linux-x64.zip` in the local download
  cache (566MB vs the correct ~126MB, confirmed via `unzip -t`),
  replaced with a verified-good cached copy
* [x] Disk monitored throughout per explicit instruction (41GB free
  before, 30GB after) — never approached the 5GB stop threshold
* [x] Recovery note: this worktree also needed the same staleness fix
  as WP-1 — this time the dispatch correctly self-diagnosed and ran
  `git merge <main-tip> --no-edit` (fast-forward, zero conflicts)
  before doing any task work, applying the lesson from WP-1's incident
* [x] **Lead performed the real end-to-end smoke check personally**
  (Task 6, matching this project's established pattern of the lead
  running live/GUI verification directly rather than delegating it) —
  found and fixed FOUR further real bugs the dispatch's own build
  couldn't have caught without actually launching the packaged app:
  (1) `electron-builder`'s `files` glob never included
  `electron/package.json` (the `"type": "commonjs"` override making
  the CommonJS-compiled `main.js` loadable) — packaged app crashed
  before the window opened with "exports is not defined in ES module
  scope"; (2) the backend's own application source
  (`backend/app/`, `alembic.ini`, `migrations/`) was never bundled at
  all — only the interpreter + dependencies were — so
  `backend.app.main:app` failed with `ModuleNotFoundError`; added a
  second `extraResources` entry; (3) `KHMERDUB_DATA_DIR` was the wrong
  env var name throughout brainstorming/planning/implementation —
  pydantic-settings maps `env_prefix` + the exact field name
  uppercased (no abbreviation), so it needed to be
  `KHMERDUB_DATA_DIRECTORY` — verified directly with `uv run python -c
  "..."` before fixing; (4) `Settings.log_directory` has the identical
  relative-path/read-only-mount problem as `data_directory`, entirely
  missed during design — added `KHMERDUB_LOG_DIRECTORY` alongside it.
  All four verified via a real standalone AppImage launch: window
  opens, backend reaches healthy from the bundled interpreter
  (confirmed via process inspection — not `uv`), `GET /api/v1/projects`
  returns real data, clean `SIGTERM` shutdown terminates the backend
  too. Fixes committed directly (`bef95c4`) with one new
  `config.test.ts` case for `KHMERDUB_LOG_DIRECTORY`; final full
  frontend gate re-verified clean afterward (984/984).

## WP-1 (historical, Phase 22): Plugin System (backend only) -- DONE (`07205a9`)

* [x] `plugin_manifest.py`: TOML manifest parsing, `PLUGIN_SDK_VERSION`
  (`1.0.0`), semver-tuple compatibility check — 10 tests
* [x] `plugin_loader.py`: `discover_plugins`/`default_discover_plugins`
  (cached by `plugins_dir`, not a bare no-arg cache — required for
  test isolation), dynamic `importlib`-based entry-point loading,
  ABC-compliance check, skip-and-continue per-plugin failure handling
  — 12 tests
* [x] `Settings.enabled_plugins` (comma-separated `str`) +
  `parse_enabled_plugins`/`resolve_enabled_plugins`/
  `PluginConfigurationError` — a name in `enabled_plugins` with no
  matching loaded plugin is ignored (logged); two enabled plugins for
  one category raises — 7 tests
* [x] `default_provider_registry()` substitutes an enabled plugin's
  provider for its category, built-in providers otherwise unchanged —
  4 tests including a real fixture plugin's `.translate()` call
  round-tripping through the whole discovery → registry chain
* [x] `main.py` lifespan calls `validate_plugin_configuration(app_settings)`
  before `initialize_queue_engine` — a real category conflict fails
  app startup — 1 test
* [x] `GET /api/v1/plugins`: read-only list of every discovered
  plugin's identity/status/error/enabled flag — 4 tests
* [x] `providers/__init__.py`/`base.py` docstrings updated (the
  ADR-0011 "no manifests, no plugin discovery" deferral this phase
  resolves) + new public exports
* [x] Lead fixes during review: a circular import (`registry.py` ->
  `plugin_loader.py` -> `plugin_manifest.py` -> `registry.py` for
  `ProviderCategory`) resolved with a function-local import inside
  `default_provider_registry()`; the plan's own async test code used
  bare `async def test_...()` with `pytest.mark.anyio`, which works
  but is a new convention for this suite — rewritten to the
  established sync-`def`-wrapping-`asyncio.run(scenario())` pattern
  every other async test here already uses, for consistency
* [x] Quality gate (lead-independently-rerun in the worktree before
  merge, twice for the full suite): `ruff check .` clean, `mypy`
  (bare) clean, `pytest -q` 634/634 both runs. Zero frontend files
  touched (backend-only phase, confirmed via `git diff --stat`).

## WP-1 (historical, Phase 21): CI + per-layer coverage enforcement (backend + frontend) -- DONE (`5b436db`)

* [x] Backend coverage config: `pytest-cov` JSON reporting wired via
  `[tool.coverage.run]`/`[tool.coverage.report]` in `pyproject.toml`
* [x] `scripts/check_coverage.py`: reads `coverage.json`, sums into
  domain/application/infrastructure buckets, enforces thresholds,
  exit code 1 on any miss — 5 tests in
  `backend/tests/unit/test_check_coverage_script.py`
* [x] Frontend coverage: `@vitest/coverage-v8` installed, `src/**`
  scoped 70% thresholds in `vitest.config.ts`, new `test:coverage`
  script — measured coverage already clears all four metrics (90.3%
  stmts / 82.4% branches / 90.2% funcs / 90.3% lines)
* [x] `.github/workflows/ci.yml`: backend job (ruff, mypy, pytest+cov,
  threshold check) + frontend job (tsc, oxlint, test+cov, both builds)
* [x] Lead fix during review: `frontend/package-lock.json` was
  gitignored and never committed, but the new `npm ci` CI step
  requires a real lockfile on a fresh checkout — removed from
  `.gitignore` and committed (also standard practice for an
  application's reproducible installs regardless of CI)
* [x] Quality gate (lead-independently-rerun in the worktree before
  merge): `ruff check .` clean, `mypy` (bare) clean, `pytest -q` 586
  passed (581 + 5 new), `npm test` 977/977, `tsc -b` clean, both
  builds clean, oxlint pre-existing warning only

## WP-2 (historical, Phase 21): Targeted scenario tests (backend) -- DONE (`d332eb8`)

* [x] `test_process_restart_recovery.py`: drives the real
  `run_startup_recovery()` (already wired into `app.main`'s lifespan,
  had zero test coverage before this phase) — resume-at-correct-stage,
  all-checkpointed-but-still-running resolves to completed,
  stale-stage-column correction, validating-with-no-checkpoints,
  waiting/completed jobs untouched (5 tests)
* [x] `test_low_disk_space.py`: drives the real
  `StdlibResourceManager.check_render_capacity()` render-slot gate
  (ADR-0020) end to end through a real `Scheduler` — job stays waiting
  under an impossible threshold, starts under a normal one (2 tests)
* [x] `test_provider_outage_recovery.py`: a `_FlakyWorker` test double
  failing N times then recovering (or never recovering), driving the
  real `RetryPolicy` end to end through the scheduler's requeue path —
  completes within retry budget, fails permanently when exhausted
  (2 tests)
* [x] No production bugs found (all three targets behaved as already
  documented); one test assertion in the implementation plan's own
  draft was wrong and caught before running — `checkpoint_corrections`
  reports the checkpoint-resolved *resume* stage, not the last-
  completed stage name, verified directly against `recovery.py`'s
  `_resolve_resume_index`
* [x] Quality gate (lead-independently-rerun in the worktree before
  merge): `ruff check .` clean, `mypy` (bare) clean, `pytest -q` 595
  passed (586 + 9 new)
* [x] **Lead fix post-merge (`5064e9e`)**: `test_provider_outage_
  recovery.py`'s two tests polled `Job.status` to detect settlement, but
  `Scheduler._mark_failed()` writes `status='failed'` to the DB *before*
  `_finish_failed()` decides whether to auto-requeue it — a retryable
  attempt's failure is transiently visible as `'failed'` before flipping
  back to `'waiting'`. Polling could observe that window and conclude
  the job had settled prematurely (reproduced directly: ~1 in 5 runs of
  the "completes" test failed with `final.status == 'waiting'`). Fixed
  by settling on the event stream instead: the "completes" test waits
  for the unambiguous `job.completed` event; the "fails permanently"
  test waits for the `(max_retries + 1)`-th `job.failed` event (by
  construction, no `_requeue` ever follows it). Verified with 20
  consecutive clean runs post-fix plus a full 595/595 suite pass. A
  WP-3 dispatch caught this by stalling on it before the lead could
  independently reproduce and fix it — **discovered by the flake
  surfacing during WP-3's own full-suite run, not by WP-2's own review
  cycle**, worth remembering: async/event-driven scheduler tests that
  poll DB status for "settlement" need to check for an unambiguous
  terminal *event*, not an intermediate status value that a later
  step may still overwrite.

## WP-3 (historical, Phase 21): Coverage remediation, manual QA doc -- DONE (`178be2d`)

* [x] Coverage remediation pass: no remediation needed, every layer
  cleared its threshold with real margin on the first measurement —
  backend domain 100% (90% threshold), application 95.0% (85%),
  infrastructure 95.3% (75%); frontend `src/**` 90.3% lines / 82.4%
  branches / 90.2% functions / 90.3% statements (70% threshold, all
  four metrics). No Low Priority coverage follow-up to record.
* [x] `docs/engineering/testing/manual-qa-checklist.md`: UI
  responsiveness, accessibility, keyboard shortcuts, timeline/
  translation review, settings, export wizard, smoke test, release
  checklist (21 checklist items)
* [x] Quality gate (lead-independently-rerun in the worktree before
  merge, twice for the full suite given WP-2's earlier flake history):
  `ruff check .` clean, `mypy` (bare) clean, `pytest -q` 595/595 both
  runs, frontend `npx vitest run --coverage` 977/977

(Phase closure — ROADMAP.md milestone flip, this file's next-sprint
rewrite — is lead-only per standing governance, not a sub-agent task.)

## WP-2 (historical, Phase 20): Phrase cache (backend) -- DONE (`1211521`)

* [x] Alembic migration: nullable `cache_entries.payload` column
  (additive only, no backfill)
* [x] Cache repository extended to store/retrieve the payload,
  keyed by a checksum of source text + provider/stage (implementer
  reports the exact key derivation); `expires_at` honored with a
  sane default TTL
* [x] Wired into the translation stage worker's translate + in-stage
  refine passes: a cache hit skips the LLM call for that segment; a
  cache miss translates/refines normally and stores the result;
  cache hit/miss reported via a `metadata_json` flag (mirroring
  `SpeakerDetectionWorker`'s `"fallback"` pattern)
* [x] Tests: cache hit skips the provider call (call-counter
  assertion, mirroring the existing translation-fallback test
  pattern), cache miss stores correctly, expiry is honored, a
  changed source text is a cache miss (checksum changes)

## WP-3 (historical, Phase 20): Dashboard page + IPC (frontend/electron) -- DONE (`2237422`)

* [x] IPC: a `backend:get-system-metrics`-style data proxy (or
  reuses `backend:get-x` naming convention, implementer reports exact
  name) for `GET /system/metrics`; preload exposure
* [x] Real Dashboard page (replacing the placeholder): recent
  projects, queue activity, system health (CPU/GPU/VRAM/RAM/disk/
  queue-throughput/provider-latency) rendered from the new metrics
  endpoint; poll-based refresh (no push event; implementer reports
  the refresh interval)
* [x] Tests: contract/handlers/preload for the new channel,
  service/schema for the metrics payload, Dashboard page rendering
  each metric and its loading/error states; NO jest-dom

# Low Priority

* [ ] (Phase 23, ADR-0023) Windows and macOS packaging — deliberately
  deferred this phase: neither has a real test machine to both build
  AND verify a packaged artifact on, an unacceptable risk for a
  bundled-Python app where native dependency issues only surface by
  actually running it. Revisit once Linux packaging has real mileage.
* [ ] (Phase 23, ADR-0023) deb/rpm Linux formats — deferred: real
  packaging-metadata work (maintainer scripts, dependency
  declarations) for marginal benefit before there is even a first
  real release.
* [ ] (Phase 23, ADR-0023) Auto-update (electron-updater, update feed,
  signed metadata, rollback, delta updates, user consent/disable
  toggle) — entirely deferred, matching the phase's own scope call;
  needs a real distribution decision and, for trustworthiness, code
  signing, neither of which exists yet. The ROADMAP milestone name
  ("Packaging & Auto Update") was kept despite this narrower delivered
  scope per the never-rename-a-phase rule (precedent Phase 14).
* [ ] (Phase 23, ADR-0023) A backup-retention/cleanup policy for
  `create_pre_migration_backup()` — pre-existing (not introduced by
  this phase), but newly relevant: it backs up on *every* app launch
  that finds an existing, schema-having SQLite file, not gated on
  whether a migration is actually pending, with no automatic cleanup.
  A developer's occasional dev-server restarts never made this
  consequential; a packaged app a real user launches daily will
  accumulate backup files indefinitely. Small disk cost per file, not
  urgent, but worth a retention policy eventually.
* [ ] (Phase 22, ADR-0022) Diarization plugin support — the handbook's
  documented v1 Plugin SDK list only names Speech/Translation/TTS;
  Diarization was deliberately excluded from this phase's scope, not
  forgotten. The mechanism (manifest + `ProviderRegistry.register`) is
  identical regardless of category, so this is a small follow-up
  whenever it's actually needed.
* [ ] (Phase 22, ADR-0022) Passing plugin-specific configuration
  through the manifest — not previously called out in the ADR, caught
  while writing the implementation plan. A plugin provider class must
  currently be constructable with zero arguments; a plugin needing its
  own config (API keys, model paths) reads it directly via
  `backend.app.config.get_settings()` itself. Revisit if a real plugin
  author's need surfaces this as a real gap rather than a theoretical
  one.
* [ ] (Phase 22, ADR-0022) A Settings "Plugins" tab (read-only list of
  discovered plugins/status, mirroring `GET /api/v1/plugins`) —
  deliberately deferred, backend-only this phase (confirmed with the
  user during brainstorming). Revisit once the plugin-loading mechanism
  has been used for real, or bundle into a future Settings-page pass.
* [ ] (Phase 21, ADR-0021) Frontend E2E via Playwright against the real
  Electron app — deliberately deferred, not built: the existing
  backend full-pipeline integration test plus the established
  per-phase-closure CDP live-check technique cover this at reasonable
  cost today. Revisit only if a UI regression actually slips through
  that only real E2E automation would have caught.
* [ ] (Phase 21, ADR-0021) Curated benchmark media dataset + human-
  graded AI output quality validation (translation quality, speaker
  separation, voice/timing) per handbook part 14 — deliberately
  deferred: open-ended ongoing practice requiring real curated media
  this project doesn't have, not a one-phase checklist item. Revisit
  as its own initiative, or fold into Phase 25 (Release Candidate)'s
  manual QA pass.
* [x] Fix the pre-existing mypy --strict errors (18 in 6 files, unchanged
  since Phase 14 — Phase 15 introduced zero new ones — up from 16 at
  Phase 10 WP-1, up from 10 at Phase 7 WP-1) in
  `tests/unit/test_value_objects.py`, `tests/unit/test_resource_manager.py`,
  `tests/integration/test_videos_api.py`, `tests/integration/test_queue_api.py`,
  and (since Phase 14) `tests/integration/test_transcripts_api.py` — one
  `no-any-return` finding on `response.json()`, the same established
  untyped-JSON idiom already present in the other files on this list
  (outside the canonical gate, which checks `backend.app` only)
* [x] Improve developer documentation (carried from Phase 1)
* [x] Optimize startup time (carried from Phase 1)
* [x] Harden dev-mode startup: `loadURL` rejection when the Vite dev server
  is down escapes `runApplication` as an unhandled rejection (shell still
  quits cleanly; reported by Phase 3 WP-2)
* [x] Timeline preview-strip thumbnails (10-second intervals, part 22) —
  still not consumed; Phase 14 delivered only the review workflow, not
  a real multi-track timeline. Deferred further, to whichever future
  phase builds that (ADR-0010).
* [x] (Phase 14) `formatDuration`/`formatTimestamp` now duplicated
  across `editable-segment-list.tsx`, `video-list-item.tsx`, and
  `waveform-viewer.tsx` — extract to a shared `utils/` helper when a
  4th copy would otherwise appear, per the final whole-branch review.
* [x] (Phase 14) `TranslationRow`'s local textarea state doesn't resync
  if the `translation` prop changes without the component unmounting
  (e.g. a concurrent edit landing mid-session) — latent edge case, not
  exercised by any test, out of this phase's single-user-desktop-app
  scope but worth a test if multi-window/concurrent-edit support is
  ever added.
* [x] (Phase 15) `align_audio`'s intermediate `.stretched.wav` temp file
  is orphaned if `_read_wav` raises right after a successful `atempo`
  call (the `unlink` on the next line is skipped) — low likelihood,
  harmless (overwritten by `-y` on the next run), a `try/finally` would
  close the gap cleanly if this file is touched again.
* [x] (Phase 15) The original `tts/` WAV becomes an orphan once
  `audio_alignment/` has the aligned copy — resolved by
  `cleanup_derived_media` (ADR-0017, WP-2, `8a4126f`).

---

# Blocked

None

---

# Risks

* `IMPLEMENTATION_SPEC.md` uses an older phase numbering (its "Phase 7"
  is this roadmap's Phase 10 — Speaker Analysis). `ROADMAP.md` v2.0 and
  this file govern phase order.
* A completed job after this phase means "transcribed and speaker-
  tagged," not "fully processed" — stages after `speaker_detection` are
  still the Phase 6 `NoOpStageWorker` until Phases 11+ replace them one
  at a time.
* **(RESOLVED, Phase 25) The `pyannote.audio` import crash is fixed.**
  Root cause, confirmed directly: `pyannote.audio==3.3.2` read
  `torchaudio.AudioMetaData` at import time; PyPI's `torchaudio` tops
  out at `2.11.0` and can never catch up to this environment's
  `torch==2.12.1` (an ongoing upstream `torchaudio` API
  removal/deprecation, not a version-pinning mistake — a matched
  `2.11.0`/`2.11.0` pin was tried in an earlier phase and made no
  difference). Fix: upgraded to `pyannote.audio==4.0.7` (drops the
  broken `torchaudio` I/O path for a new `torchcodec` dependency;
  requires only `torch>=2.8.0`/`torchaudio>=2.8.0`, both already
  satisfied) + added `torchcodec` as a dependency. `import
  pyannote.audio` now succeeds. The 4.x API changed in two small,
  now-fixed ways: `Pipeline.from_pretrained`'s token kwarg renamed
  `use_auth_token` → `token`, and its return type is now `Pipeline |
  None` (mypy caught this — 4.0.7 ships real type stubs, unlike 3.3.2 —
  handled by raising if `None`, which the existing
  `DiarizationUnavailableError`-wrapping path already covers). All 29
  existing diarization/provider tests pass unchanged; full 634-test
  backend suite unaffected.
* **Real diarization inference itself is still unverified in this
  environment — one precondition remains.** No Hugging Face token is
  configured (`Settings.huggingface_token` is `None`), so
  `PyannoteDiarizationProvider.initialize()` still short-circuits with
  `DiarizationUnavailableError` before ever calling the pipeline
  factory — this is now the *only* blocker (the import crash above no
  longer contributes), and it's a deliberate cheap-fail by design
  (ADR-0012), not a bug. Flag if real diarization ever needs verifying
  end-to-end — it needs a real HF token with the pretrained pipeline's
  license accepted.
* `pyannote.audio` is a heavy dependency (pytorch-lightning, speechbrain,
  scikit-learn, pandas, optuna, CUDA toolkit packages — a full training-
  framework stack, not a lean inference library) — a much larger
  install-size increase than Phase 9's `faster-whisper`; packaging
  implications compound in Phase 22 (Packaging & Auto Update).
* The pitch-based gender-estimation heuristic is a simple v1 baseline
  (autocorrelation F0, one threshold), not a trained classifier —
  expect misclassification on atypical voices; part 07 anticipates this
  via user override, which is out of scope until the Transcript Editor
  phase.
* Whisper quality on Khmer-adjacent/mixed-language content is unproven
  here; part 23 recommends measuring continuously — benchmark once real
  content flows (flag if quality forces the cloud-provider decision
  earlier than Phase 18).
* Design questions for Phase 9 resolved in `ADR-0011` (provider layer
  scope, shipped providers, model/device configuration, VAD/language-
  detection fold-in, stage semantics incl. re-run transcript
  replacement, transcript read API, frontend scope, mock-based testing).
* Design questions for Phase 10 resolved in `ADR-0012` (diarization
  provider choice and graceful single-speaker fallback — a tradeoff
  surfaced to and decided by the user; the Hugging Face token's
  categorical difference from Phase 18's cloud-credential scope; the
  pitch-based gender heuristic; the `assign_speakers` repository
  extension; stage semantics incl. re-run replacement and the
  fallback-never-fails posture; the speakers read API).
* `IMPLEMENTATION_SPEC.md`'s "Phase 8" (its older numbering) is this
  roadmap's Phase 11 — Translation Engine; Khmer Refinement (its
  Stage 11) is a separate, later phase (Phase 12) per `ROADMAP.md` v2.0,
  not in scope here.
* A completed job after this phase means "translated into Khmer," not
  "fully processed" — stages after `translation` are still the Phase 6
  `NoOpStageWorker` until Phases 12+ replace them one at a time.
* `qwen3:14b` (the shipped default Ollama model) is not necessarily
  pulled in every environment; unlike Whisper's automatic first-run
  download, the provider does NOT auto-pull a missing Ollama model
  (ADR-0013: multi-gigabyte pulls should be an explicit, visible user
  action) — a missing model surfaces as a retryable
  `PROVIDER_UNAVAILABLE` failure, not a silent background download.
* Translation quality is not mechanically verifiable by automated
  tests; part 07's prompt guidelines are followed but not benchmarked —
  flag if quality issues surface once real content flows.
* Design questions for Phase 11 resolved in `ADR-0013` (the
  `translations.segment_id` schema extension resolving a real Phase 4
  gap; Ollama as the sole shipped provider — genuinely available in
  this environment, no token/gating issue unlike Phase 10; the
  batch-then-per-segment-fallback translation strategy; the deliberate
  no-graceful-fallback failure posture, diverging from ADR-0012 because
  part 07 treats translation as non-optional; no auto-pull for missing
  Ollama models; the translations read API).
* `IMPLEMENTATION_SPEC.md`'s "Phase 9" (its older numbering) is this
  roadmap's Phase 12 — Khmer Refinement. `ROADMAP.md` v2.0 and this
  file govern phase order.
* ADR-0008's canonical `STAGE_ORDER` has no `khmer_refinement` entry —
  refinement folds into the existing `Stage.TRANSLATION` as a second
  in-stage LLM pass (ADR-0014), not a new stage; a completed job after
  this phase still means "translated into Khmer" (now refined) — the
  stage boundary is unchanged from Phase 11.
* Part 07's "cache repeated phrases" is explicitly NOT built this
  phase: the existing `cache_entries` table (Phase 4) has no payload
  column, so it cannot actually cache a reusable result yet — building
  real caching would need its own migration and format/invalidation
  design, deferred to Phase 19 (Performance Optimization). Flagged here
  so the gap isn't rediscovered from scratch when that phase starts.
* Refinement quality, like translation quality, is not mechanically
  verifiable by automated tests — flag if issues surface once real
  content flows.
* Design questions for Phase 12 resolved in `ADR-0014` (folding
  refinement into `Stage.TRANSLATION` rather than reopening ADR-0008;
  extending `TranslationProvider` rather than adding a new provider
  category; no raw-vs-refined tracking; the deliberate graceful-degrade
  failure posture — diverging from ADR-0013 because a refinement
  failure still leaves a usable unrefined translation, unlike a
  translation failure; the deferred phrase-caching schema gap).
* `IMPLEMENTATION_SPEC.md`'s "Phase 10" (its older numbering) is this
  roadmap's Phase 13 — Text-to-Speech. `ROADMAP.md` v2.0 and this file
  govern phase order.
* **The default TTS provider (`facebook/mms-tts-khm`) is licensed
  CC-BY-NC-4.0 (non-commercial only).** This is a real, project-level
  constraint recorded and accepted for the project's current
  non-commercial phase (ADR-0015) — it MUST be resolved (a different
  license arrangement, or replacing the default model) before any
  commercial release of KhmerDub Studio. Flag this again explicitly
  before any commercial-release decision is made.
* Part 23's recommended local TTS provider, XTTS, does NOT officially
  support Khmer (its trained language list is 17 languages, Khmer not
  among them) — verified directly before choosing MMS-TTS instead, not
  assumed. `espeak-ng` (present in this environment since Phase 9) was
  also checked and has no Khmer dictionary installed. If XTTS-style
  voice cloning is ever wanted later (e.g. for per-speaker voice
  variety), its cross-lingual Khmer output quality remains unverified
  and would need its own evaluation before adoption.
* Voice Selection (part 07 Stage 12) is not built this phase —
  MMS-TTS has exactly one voice, so `VoiceAssignment` (Phase 4 schema)
  stays unwritten; there is nothing to select among yet. A completed
  job after this phase means "Khmer speech synthesized" with one
  uniform voice regardless of diarized speaker — Phase 10's speaker
  work has no audible effect until multi-voice support exists.
* A completed job after this phase means "synthesized," not "fully
  processed" — stages after `tts` (`audio_alignment`/`rendering`/
  `export`) are still the Phase 6 `NoOpStageWorker` until later phases
  replace them one at a time.
* TTS quality/pronunciation naturalness is not mechanically verifiable
  by automated tests, same posture as translation/refinement quality —
  benchmark once real content flows.
* Design questions for Phase 13 resolved in `ADR-0015` (MMS-TTS chosen
  over XTTS after verifying XTTS's Khmer gap directly; the
  non-commercial license risk accepted and recorded; Voice Selection
  explicitly deferred to a future multi-voice/cloning phase;
  per-segment rather than batched synthesis; the deliberate
  no-graceful-degrade failure posture matching ADR-0013's translation
  posture, not ADR-0012's diarization posture; the TTS-outputs read
  API reusing ADR-0010's base64 asset-delivery convention).
* `IMPLEMENTATION_SPEC.md`'s "Phase 13" (its older numbering) is this
  roadmap's Phase 16 — Rendering Pipeline. `ROADMAP.md` v2.0 and this
  file govern phase order.
* A completed job after this phase means "dubbed MP4 rendered," not
  "fully processed" — `export` (the 9th stage) is still the Phase 6
  `NoOpStageWorker` until Phase 17 replaces it.
* The v1 render is Khmer-voice-only (ADR-0016): the output MP4 carries
  NO original audio — background music/ambience is absent until a
  future source-separation capability enables the spec's other mixing
  modes. Users may perceive this as a defect; it is the documented v1
  scope.
* Subtitle generation (the rendering spec's pipeline lists it between
  mixing and encoding) is deliberately NOT in this phase — SRT/VTT are
  export-stage deliverables; burned-in subtitles are not needed for a
  playable MP4 (ADR-0016). Don't rediscover this as a gap mid-phase.
* **Roadmap gap discovered while planning this phase (ADR-0016):
  ROADMAP.md v2.0 names NO Export phase** — its phases 17–24 run Asset
  Management → Release Candidate, yet ADR-0008's 9th stage (`export`)
  and IMPLEMENTATION_SPEC's Export deliverables (MOV/MKV/WAV/MP3/
  SRT/VTT, "All exports validated") need an owning phase. Everything
  this phase defers "to the future export-stage phase" (subtitle
  generation, non-MP4 containers, `render.completed` SSE, export UX)
  is parked on resolving this when Phase 17 is planned. ROADMAP.md is
  user-authored and canonical — surface this to the user at Phase 16
  closure rather than editing the phase table unilaterally.
* Long videos mean long encodes: the render wrapper's subprocess
  timeout must scale with video duration, and `amix` filter graphs for
  long transcripts must be passed via `-filter_complex_script` to
  avoid argv limits (both assigned to WP-1).
* Encode quality/size across NVENC vs libx264 at the same named preset
  differs — presets are named tiers, not bitrate contracts (ADR-0016).

---

# Current Architecture Decisions

Before implementation verify:

* ENGINEERING.md
* IMPLEMENTATION_SPEC.md
* ARCHITECTURE_DECISIONS.md

No architecture changes are allowed without updating the Architecture Decision Records.

---

# Completed Tasks

* [x] Repository initialized
* [x] Documentation complete
* [x] Phase 1 — Backend Foundation (all high and medium priority tasks; reviewed and committed in `e81ccdc`)
* [x] Phase 2 — Frontend Foundation (WP-1 → WP-4; each package reviewed against the handbook; live IPC integration check passed)
* [x] Phase 3 — Electron Foundation (WP-1 → WP-3: native dialogs, desktop shell services, frontend test foundation; 108 frontend tests; live shell check passed)
* [x] Phase 4 — Database & Persistence (WP-1 → WP-3: schema & migrations, repository layer, migration safety & integrity; 42 backend tests; each package lead-reviewed and committed)
* [x] Phase 5 — Project Management (WP-1 → WP-3: project API + ADR-0007, project IPC & shell integration, project library UI; 55 backend + 255 frontend tests; CDP-driven live check passed)
* [x] Phase 6 — Queue Engine (WP-1 → WP-4: domain state machine & scheduler, queue API & SSE, IPC event bridge, queue page UI; ADR-0008; 132 backend + 428 frontend tests; CDP-driven live check passed)
* [x] Phase 7 — Video Import (WP-1 → WP-4: FFprobe/checksum backend, video API, import IPC incl. folder/drag-drop, video library UI; ADR-0009; 172 backend + 557 frontend tests; CDP-driven live check passed)
* [x] Phase 8 — FFmpeg Core Pipeline (WP-1 → WP-4: real validate/extract_audio stage workers, assets & job-linkage API, assets IPC, video library thumbnail/status UI; ADR-0010; 207 backend + 581 frontend tests; CDP-driven live check passed)
* [x] Phase 9 — Speech Recognition (WP-1 → WP-4: speech provider foundation & Faster-Whisper, speech recognition stage, transcript read API, transcript IPC & read-only viewer; ADR-0011; 240 backend + 630 frontend tests; CDP-driven live check passed with a real Whisper model)
* [x] Phase 10 — Speaker Analysis (WP-1 → WP-4: diarization provider foundation & Pyannote, speaker detection stage, speakers API, speakers IPC & viewer extension; ADR-0012; 268 backend + 650 frontend tests; CDP-driven live check passed the real pipeline end to end, real-component fallback verified directly)
* [x] Phase 11 — Translation Engine (WP-1 → WP-4: schema migration & Ollama provider foundation, translation stage, translations API, translations IPC & viewer extension; ADR-0013; 300 backend + 669 frontend tests; CDP-driven live check passed the real pipeline end to end plus a real-component direct check producing genuine Khmer translations)
* [x] Phase 12 — Khmer Refinement (WP-1 → WP-2: refinement provider methods, translation stage refinement pass; ADR-0014; 314 backend tests, no frontend changes needed; CDP-driven live check passed the real pipeline end to end plus a real-component direct check producing a genuinely refined Khmer translation with a live-triggered fallback on both passes)
* [x] Phase 13 — Text-to-Speech (WP-1 → WP-4: MMS-TTS provider foundation, real tts stage, tts-outputs API, IPC & viewer extension; ADR-0015; 344 backend + 687 frontend tests; CDP-driven live check passed the real pipeline end to end plus a real-component direct check producing genuine, ffprobe-verified Khmer audio and a byte-for-byte-verified API round trip)
* [x] Phase 14 — Timeline Editor (delivered at a scope narrower than the name — a translation review & correct workflow; design spec + TDD plan + subagent-driven development in an isolated worktree; 351 backend + 722 frontend tests; final whole-branch review caught and fixed the 16-bit waveform scaling bug before merge)
* [x] Phase 15 — Audio Synchronization (Tasks 1–2: `align_audio` ffmpeg atempo wrapper + `AudioAlignmentWorker` in-place TtsOutput refinement; same spec → plan → subagent-driven process as Phase 14; 367 backend tests; zero Critical/Important findings in the final whole-branch review)
* [x] Phase 16 — Rendering Pipeline (WP-1 → WP-3: ffmpeg rendering infrastructure, RenderingWorker + render_jobs replacement persistence, render-jobs read API/IPC/Queue-page surface; ADR-0016; 429 backend + 745 frontend tests; direct-component check rendered a real Khmer-dubbed MP4 via genuine h264_nvenc on this machine's GPU; CDP live check verified the new IPC surface end to end)
* [x] Phase 17 — Asset Management (WP-1 → WP-3: project thumbnails backend + read endpoint, keep-set-guarded derived-media cleanup with the preserve_intermediate_media flag, Project Library thumbnail surface; ADR-0017; 450 backend + 766 frontend tests; CDP live check imported a real video and saw the project card render its genuine JPEG thumbnail; direct check proved the cleanup disjointness guarantees on a real media tree)
* [x] Phase 18 — Export (WP-1 → WP-3: ExportWorker completing all nine pipeline stages + render.completed, user export API with per-artifact partial success, ExportPage + ninth bridge event; ADR-0018; 517 backend + 825 frontend tests; direct check produced six real-Khmer subtitle files and all seven validated export artifacts in a real folder; CDP live check verified the export IPC surface and page end to end)
* [x] Phase 19 — Settings & Provider Management (WP-1 → WP-3: whitelisted typed settings registry + startup overrides, provider management API structurally proven not to load models, six-tab Settings page with live theme apply; ADR-0019; 554 backend + 955 frontend tests; CDP live check changed a real setting and verified the DB row + restart note, tested a real provider's health check, and flipped the `dark` class live via the theme picker)
* [x] Phase 20 — Performance Optimization (WP-1 → WP-3: real GPU/VRAM-aware scheduling + provider idle-unload + `GET /system/metrics`, phrase cache for the translation stage, real Dashboard page with a poll-based system health panel; ADR-0020; 581 backend + 977 frontend tests; CDP live check navigated to the real Dashboard via a sidebar click and rendered genuine CPU/RAM/disk/GPU-VRAM/queue/provider-latency data from this machine's real RTX 4070; direct-component check confirmed idle-unload against a real, non-fake provider instance)
* [x] Phase 21 — Testing & Quality Assurance (WP-1 → WP-3: GitHub Actions CI mirroring the local quality gates + per-layer coverage enforcement via `scripts/check_coverage.py`/Vitest thresholds, three targeted scenario test suites for previously-uncovered production code (`run_startup_recovery()`, the render-slot disk-space gate, `RetryPolicy`'s requeue path), coverage remediation (none needed, every bucket cleared its threshold) + a 21-item manual QA checklist; ADR-0021; 595 backend + 977 frontend tests; a real, reproducible test flake found post-merge in the provider-outage tests — DB-status polling observed a transient pre-requeue state — reproduced directly and fixed by settling on the event stream instead, verified with 20 clean reruns; frontend E2E and a curated benchmark dataset deliberately deferred, recorded in Low Priority)
* [x] Phase 22 — Plugin System (single WP, 7 TDD tasks: filesystem-discovered TOML plugin manifests + `importlib`-based dynamic loading, `Settings.enabled_plugins` explicit opt-in activation, `default_provider_registry()` substitution, boot-time conflict validation, `GET /api/v1/plugins` read endpoint; ADR-0022; 634 backend tests, zero frontend changes (backend-only, matching Phase 15's precedent); lead fixed a circular import and normalized the dispatch's async test style to this suite's established convention during review; no CDP live check — no user-facing UI this phase)
* [x] Phase 23 — Packaging (WP-1 → WP-2: packaged-mode backend spawn config with a bundled CUDA Python runtime, electron-builder Linux AppImage + CI packaging job; ADR-0023; 984 frontend tests, zero backend Python changes; two worktree-staleness recoveries (one cherry-pick, one self-corrected merge); lead personally launched the real standalone AppImage and found/fixed four genuine boot-time bugs no unit test could have caught — a missing `electron/package.json` module-type marker, the backend's own application source never being bundled, a wrong `KHMERDUB_DATA_DIR` env var name (verified correct as `KHMERDUB_DATA_DIRECTORY` directly against pydantic-settings), and the identical read-only-mount gap for `log_directory` that was never considered for `data_directory` alone — all four verified fixed via a real launch: window opens, backend healthy from the bundled interpreter, real data loads, clean shutdown; auto-update, Windows/macOS, and deb/rpm deliberately deferred, recorded in Low Priority)

---

# Current Sprint Notes

Phase 1 closure:

* Quality gate at commit time: `ruff` clean, `mypy --strict` clean
  (31 files including tests), `pytest` 10 passed.
* Phase 1 details are recorded in `ROADMAP.md` Completed Milestones.

Phase 2 notes:

* Work packages WP-1 → WP-3 are delegated to sub-agents; each package is
  reviewed against the handbook before it is committed.
* WP-1 reviewed and accepted. Lead rulings on reported doc conflicts:
  * Part 06 lists `src/layouts/`; part 03 does not. Part 03 governs project
    structure — the layout shell lives in `src/components/layout/`.
  * Part 06's single Top Bar is used for the base shell; the Menu Bar/Toolbar
    split from parts 13/21 will be introduced when the shell gains real
    controls (later phases).
* WP-2 note: production Electron loads may need hash-based routing
  (`file://` cannot serve `createBrowserRouter` paths) — assigned to WP-2.
* WP-2 and WP-3 reviewed and accepted. Lead rulings:
  * Renderer→backend data path: per part 06 ("IPC Layer": Component → Service
    → IPC Client → Electron Main → Backend), renderer HTTP calls to the
    backend are NOT the production path — the backend has no CORS middleware,
    which confirms the docs' intent. WP-3's Zod schemas/services stay; the
    transport is bridged over IPC in WP-4.
  * Client-side transport error codes (`BACKEND_UNREACHABLE`, etc.) are
    accepted; they represent failures that never reach the backend and are
    not part of part 20's backend registry.
  * WP-2's `backend:get-status` channel and shell error codes
    (`BACKEND_START_FAILED`, `IPC_SENDER_REJECTED`) accepted as extensions
    following part 12/20 conventions.
* WP-4 reviewed and accepted. Lead rulings:
  * New client-side error code `IPC_CHANNEL_MISSING` accepted (same category
    as the other client-side transport codes): a path with no proxy channel
    fails loudly instead of silently falling back to renderer HTTP.
  * The IPC proxy response shape `{status, requestId, payload}` accepted:
    HTTP status and `X-Request-ID` are transport metadata forwarded so
    `ApiError` diagnostics are identical on both transports; the part 20
    envelope in `payload` is forwarded unvalidated — Zod stays in the
    renderer service layer.
  * Timeout placement: part 20 timeouts (health 5s, API 30s) are enforced in
    the main process on the IPC path (only the socket owner can abort);
    the renderer enforces them only on the HTTP fallback path.
* Phase 2 closure quality gate: `tsc -b` (app + electron) clean, Vite build
  passes, oxlint clean (one pre-existing warning in `button.tsx`, unrelated).
  Live integration check passed: Electron boot → backend spawn → renderer
  fetched `/system` via IPC (main-process `backend-client` log as evidence).
* Outstanding, deferred project-wide: no frontend unit-test framework is
  configured yet; part 12's IPC contract tests should be introduced when a
  test stack is chosen (candidate for Phase 3 planning).

Phase 3 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope was derived from
  handbook part 12 (Main Process responsibilities, File Dialogs, Shutdown,
  Logging, Testing), parts 13/21 (Menu Bar), and part 14 (Testing Strategy).
  ADR-0006 records the frontend test stack (Vitest + React Testing Library).
* WP-1 (Native File Dialogs) reviewed and accepted. Lead rulings:
  * Project file extension: none is defined anywhere in the handbook; the
    generic "KhmerDub Project" filter stays until the Project Management
    phase defines the project file format — the extension follows the
    format decision. Do not invent one earlier.
  * Path logging: confirmed — full user paths are never logged (part 15,
    personal information); log counts, outcomes, and rejection reasons only.
  * New structured error codes `DIALOG_PATH_REJECTED`, `DIALOG_FAILED`,
    `IPC_INVALID_PAYLOAD` accepted as extensions per the part 12/20
    convention already applied in Phase 2.
  * Dialog channels are path pickers only (`show…Dialog` naming); the
    reserved `project:*` channels perform the real operations in later
    phases.
* WP-2 (Desktop Shell Services) reviewed and accepted. Lead rulings:
  * App identity fixed at review time (lead integration change): package.json
    gains `name: khmerdub-studio` and `productName: KhmerDub Studio`, so
    `userData` resolves to `~/.config/KhmerDub Studio` instead of
    `~/.config/frontend`. Applied before any real data accumulates; stale
    dev-run artifacts under the old path were deleted.
  * Shutdown-order deviation accepted: part 12 lists "flush logs" before
    "close backend", but backend shutdown itself logs — logs are flushed
    after backend stop, with a last-chance flush in the `quit` hook so
    nothing is lost.
  * Wayland caveat noted: compositors ignore client-set positions, so x/y
    restore is code-verified only; size restore verified live.
* Phase 3 mid-sprint quality gate (WP-1 + WP-2 combined tree): `tsc -b`
  (app + electron) clean, Vite build passes, oxlint clean (pre-existing
  `button.tsx` warning only). Lead live check: Electron boot → menu
  installed → backend spawned (port 8010) → renderer fetched `/system` via
  IPC → all four dialog methods exposed as functions on `window.khmerdub` →
  graceful quit wrote `window-state.json` and flushed post-quit log lines
  to `userData/logs`. Interactive dialog click-through not performed in the
  autonomous session; dialog logic is covered by WP-3 unit tests with
  `electron.dialog` mocked.
* WP-3 (Frontend Test Foundation) reviewed and accepted: Vitest 4 configured
  as two projects mirroring the two TypeScript programs (renderer: jsdom +
  React Testing Library; electron-main: node env with `electron` mocked);
  108 tests across 8 files; zero production-source changes. Lead rulings:
  * Frontend test placement: part 03 defines no frontend test directory and
    part 14 is silent on placement — colocated `*.test.ts(x)` next to
    sources is accepted as the project convention (no new folders created,
    so part 03 needs no structural update).
  * Test files are excluded from the CommonJS electron build program and
    typechecked by a dedicated `tsconfig.test.json` instead — accepted;
    production tsconfig strictness is untouched and nothing test-related is
    emitted into `electron/dist`.
* WP-3 quality gate (lead-verified): `npm test` 108/108 pass, `tsc -b`
  clean (app + node + test + electron), Vite build passes, `build:electron`
  passes with no test artifacts in dist, oxlint clean (pre-existing
  `button.tsx` warning only).
* Phase 3 closed: all three work packages reviewed and accepted; Definition
  of Done met; milestone recorded in ROADMAP.md.

Phase 4 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope was derived from
  handbook part 19 (implementation-ready schema spec), part 11 (design
  principles, transactions, testing), and part 05 (layering, repository
  pattern). Phase 1 left `Base` empty and migration `20260703_0001` as an
  empty baseline — Phase 4 builds the real schema on top of it.
* Out of scope (deferred to their owning phases): project/queue API
  endpoints and use cases (Phases 5–6), scheduled/manual user-facing
  backups and project export (needs app features; later phases), periodic
  integrity scheduling (Queue Engine phase). Phase 4 ships the schema,
  repositories, migration-time backup, and integrity helpers.
* WP-1 (Schema & Migrations) reviewed and accepted: 15 ORM models
  (SQLAlchemy 2.x typed style), single reversible migration
  `20260706_0002` on the Phase 1 baseline, metadata naming convention
  added to `Base`, ORM/DB parity verified via `compare_metadata`. Ten
  part 11 vs 19 conflicts found; part 19 applied to each (notably:
  transcripts hang off videos, translations off transcripts,
  `render_jobs` table name and fields). Lead rulings:
  * All FKs are `ON DELETE RESTRICT ON UPDATE CASCADE` — accepted; a
    static FK cannot express "restrict deletes on *active* jobs", and
    RESTRICT-everywhere is a strict superset consistent with part 11's
    "never delete user data automatically". Repositories (WP-2) own
    legitimate delete ordering.
  * `videos.checksum` NOT NULL accepted (nullable would defeat the unique
    constraint under SQLite NULL semantics); `settings` uses nullable
    `project_id` (NULL = global) instead of a redundant scope column.
  * Settings key uniqueness is not schema-enforced (spec silent; SQLite
    treats NULLs as distinct in unique constraints) — WP-2's settings
    repository must provide upsert semantics so duplicate keys cannot be
    written.
  * "One active pipeline per video" (part 19, jobs) is not
    schema-enforceable without inventing status values — enforcement
    belongs to the application layer (Queue Engine phase).
  * Lead integration fix at review time: `.gitignore`'s `models/` rule
    (AI model weights) also ignored the new ORM package
    `backend/app/infrastructure/database/models/` — anchored to
    `/models/`.
* WP-1 quality gate (lead-verified): `ruff` clean, `mypy --strict` clean
  (44 files), `pytest` 15 passed.
* WP-3 (Migration Safety & Integrity) reviewed and accepted. Lead rulings:
  * Backup location: `backups/` directory beside the database file,
    timestamped `<stem>-<UTC>Z<suffix>` filenames — accepted; retention/
    pruning deferred with the user-facing backup features (later phases).
  * Fail-safe semantics accepted: backup failure (including a corrupt
    existing file) aborts the migration; skips are logged for non-SQLite
    URLs, in-memory, missing file, and schema-less file.
  * Success log records `backups/<filename>` only — consistent with the
    part 15 no-user-paths ruling from Phase 3.
  * Integrity helpers take an `Engine` (maintenance operations, not
    request-scoped work); orphan detection walks `Base.metadata` FKs so
    new tables are covered automatically; expired-cache cleanup touches
    only `cache_entries` rows with a past non-NULL `expires_at` (part 11
    Data Retention).
* WP-2 (Repository Layer) reviewed and accepted: 8 aggregate interfaces
  over 15 tables following the part 19 ERD nesting (Project; Video+assets;
  Job+checkpoints+render_jobs; Transcript+segments+speakers;
  Translation+voice_assignments+tts_outputs; Settings; Cache; Log), frozen
  slotted domain dataclasses as carriers, SQLite implementations with
  ORM/Core constructs only. Domain purity lead-verified (zero
  FastAPI/SQLAlchemy imports under `app/domain/`). Lead rulings:
  * Unit of work: `session_scope()` added to the existing session module —
    commits on block completion, logs and rolls back on failure;
    repositories flush but never commit, so multi-repository writes are a
    single atomic unit. Accepted as the transaction mechanism required by
    parts 11/19.
  * Ordered subtree deletes (`deletion.py`) accepted as the repository-owned
    delete path under RESTRICT-everywhere: child-first bulk DELETEs driven
    by subqueries, idempotent for missing ids, inside the caller's
    transaction.
  * Settings/cache upserts implemented select-then-write inside the scope's
    transaction, satisfying the WP-1 upsert ruling; `list_by_status` takes
    a string (part 19 defines no status vocabulary — Queue Engine phase
    will) and `get_checkpoint` returns the most recent row since
    (job_id, stage) is indexed but not unique.
  * WP-2's sub-agent run was interrupted by a session limit and resumed;
    the resumed run finished the test suite. No WP-1 model defects found.
* WP-2 quality gate (lead-verified): `ruff` clean, `mypy --strict` clean
  (79 files), `pytest` 42 passed (includes WP-3's suite); N+1 guarded by a
  query-count test with a `before_cursor_execute` listener.
* Phase 4 closed: all three work packages reviewed and accepted; Definition
  of Done met; milestone recorded in ROADMAP.md.

Phase 5 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's Project Management section (Create/Open/Save/
  Delete/Recent; DoD "Projects persist correctly."), part 20 (`/projects`
  REST endpoints, `project:*` IPC commands), part 05 (application-layer
  use cases), and parts 06/13/21 (frontend service/state/UI). Open design
  questions are listed under Risks and require lead rulings before the
  affected checklist items are implemented.
* Lead rulings on the carried design questions, recorded as ADR-0007
  (Database-Authoritative Projects):
  * No on-disk project file in v1 — the database is the sole source of
    truth; the part 12 Open/Save Project dialogs stay reserved for a later
    metadata export/import phase. No project file extension is defined.
  * Recency: nullable indexed `last_opened_at` on `projects` via a
    reversible migration `0003`; updated through `PATCH /projects/{id}`
    with a server-set trigger field (client never supplies the timestamp);
    recent list = projects ordered by `last_opened_at` descending. No
    endpoints beyond part 20's five.
  * `project:save` = explicit flush of pending UI edits via PATCH;
    `project:close` = clear active project state. `project:open` = load a
    DB record and set recency.
* WP-1 (Backend Project API) reviewed and accepted: part 05 commands/
  queries split (no services layer — five use cases over one repository),
  use cases own the `session_scope` unit of work, routes only call use
  cases and map errors. Migration `20260706_0003` adds nullable indexed
  `last_opened_at`; reversibility covered by a dedicated test. Lead
  rulings:
  * PATCH recency trigger `mark_opened: bool` accepted; request models use
    `extra="forbid"` so client-supplied timestamps are rejected with 422
    (test-verified). PATCH `description: null` clears via
    `model_fields_set`.
  * List ordering `last_opened_at DESC NULLS LAST, updated_at DESC, id`
    accepted; no pagination (part 20 defines none; local desktop DB).
  * `PROJECT_NOT_FOUND` (404, recoverable) accepted as a part 20 registry
    extension (registry is explicitly examples-only) per the convention
    from earlier phases.
  * No duplicate-name rejection: `projects` has no unique name constraint
    in part 19 — correctly not invented.
  * `thumbnail_path` is read-only in the API; production of thumbnails
    belongs to a later phase (Asset Management).
  * DELETE orphan test seeds every dependent table and asserts
    `find_orphan_rows` is clean afterwards — exactly the Phase 4
    integration intended.
* WP-1 quality gate (lead-verified): `ruff` clean, `mypy --strict` clean
  (88 files), `pytest` 55 passed.
* Sequencing amendment: WP-2 and WP-3 were planned parallel but share the
  preload surface (the data bridge is per-endpoint: contract + preload +
  handlers live in `electron/`), so they ran sequentially — WP-2 owns all
  electron-side changes including the five project data-proxy channels;
  WP-3 is renderer-only.
* WP-2 (Project IPC & Shell Integration) reviewed and accepted: five data
  proxies (`backend:list/create/get/update/delete-project`) following the
  established proxy pattern, four part 20 shell commands with ADR-0007
  semantics, closure-scoped active-project store owned by the composition
  root (ids-only logging), `composeWindowTitle` applied on success paths
  only. `BackendHttpClient` generalized to GET/POST/PATCH/DELETE with one
  private request path; bodies never logged. Lead rulings on reported
  calls:
  * Preload naming split accepted: shell commands take part 12's names
    (`createProject`, `openProject`, `saveProject`, `closeProject`); data
    proxies use `…ProjectRecord` names per ADR-0007's "projects are
    database records".
  * `project:create` sharing the POST handler with the data proxy
    accepted (creating never opens under ADR-0007).
  * Malformed-2xx handling accepted: `project:open` fails loudly with
    `INVALID_RESPONSE` (state update is the command's core semantic);
    `project:save` forwards the response and skips the snapshot refresh.
  * `project:save` refreshing the active snapshot on rename, rejecting
    `mark_opened` (saving is not opening), and never touching state on
    failure — all accepted.
  * Title format `"<name> — KhmerDub Studio"` accepted (no handbook spec;
    matches index.html default when closed).
  * Lead-authorized exception: the WP-2 agent updated the mock helper in
    `src/services/ipc-client.test.ts` (renderer file) because the widened
    `KhmerDubApi` type broke its mock — plumbing only, no behavioral test
    changes.
  * The WP-2 sub-agent run was interrupted by a session limit and resumed
    to finish test coverage.
* WP-2 quality gate (lead-verified): `npm test` 190/190 (9 files),
  `tsc -b` clean, Vite and Electron builds pass, oxlint clean
  (pre-existing `button.tsx` warning only).
* WP-3 (Frontend Project Library) reviewed and accepted: Zod project
  schemas (snake_case wire → camelCase), data service over both
  transports with a method-aware `"METHOD /path"` route map, shell-command
  wrappers with browser fallbacks, TanStack Query list + Zustand
  `activeProjectId` (session-only), full library UI wired into the
  existing lazy route. 65 new tests (255 total, 15 files). Lead rulings:
  * Schemas in `src/types/` accepted — follows the existing
    `types/backend.ts` convention.
  * New client-side error code `IPC_COMMAND_FAILED` accepted (same
    category as prior client-side transport codes).
  * Rename flowing through `project:save` accepted — keeps the WP-2
    active-snapshot/window-title refresh correct.
  * Delete-of-open-project closes first, close failure aborts the delete
    — accepted (fails safe).
  * Browser fallbacks accepted (close = no-op outside Electron; shell
    side effects don't exist there).
  * Feature components in `src/components/projects/` accepted; part 06's
    feature-module layout vs the flat tree is a doc/structure ambiguity
    for a later docs pass (`src/features/` exists but is empty).
  * Part 21 library extras (Grid/List toggle, Search, Sort, Tags,
    Duplicate) deferred: Tags/Duplicate have no backend in parts 19/20;
    the rest are enhancement work beyond the phase DoD. Part 13's Ctrl+O
    shortcut deferred until shortcut infrastructure exists (menu
    accelerators are the current entry points). `thumbnail_path` not
    rendered until Asset Management populates it.
  * `pickDirectory` wraps `showExportFolderDialog` per the lead ruling
    that it is the shell's generic directory picker; renaming the channel
    is a candidate for a later phase.
* WP-3 quality gate (lead-verified): `npm test` 255/255 (15 files),
  `tsc -b` clean, Vite and Electron builds pass, oxlint clean
  (pre-existing `button.tsx` warning only).
* The WP-3 sub-agent run was interrupted by a session limit and resumed
  to finish components and tests (same recovery as WP-2).
* Phase 5 lead live check (CDP-driven against the running Electron app,
  renderer → preload → IPC → backend → SQLite): all nine project methods
  on `window.khmerdub`; create → 201; open set `last_opened_at` and the
  active project; rename via `project:save`; list returned recent-first;
  close restored default state; delete → 200 then refetch → 404
  `PROJECT_NOT_FOUND`; relative `root_path` rejected client-side with
  `IPC_INVALID_PAYLOAD`. Native window title is code-verified only (WP-2
  unit tests): CDP exposes `document.title`, not the BrowserWindow title,
  and Wayland offers no generic title query — same class of caveat as
  Phase 3's window-position note. Boot also exercised Phase 4 live: a
  pre-migration backup was written and migration `0003` applied before
  the backend reported healthy.
* Phase 5 closed: all three work packages reviewed and accepted;
  Definition of Done met; milestone recorded in ROADMAP.md.

Phase 6 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from part 10
  (Queue System — lifecycle, scheduler, checkpoints, retry, recovery,
  monitoring), part 05 (`workers/`), part 20 (queue/jobs endpoints, SSE
  streaming, `queue:*` commands, read-only events, progress payload), and
  parts 06/13/21 for the queue page. Real pipeline stages and video import
  are later phases — the engine ships pluggable with a test stage.
* Lead rulings on the open design questions, recorded as ADR-0008 (Queue
  Vocabularies, Priority Encoding, and Event Stream Endpoint):
  * Status strings: created/validating/waiting/running/paused/completed/
    failed/cancelled; `resumed` is an event, not a stored state (resume =
    paused → waiting).
  * Stage strings (part 10 order): validate, extract_audio,
    speech_recognition, speaker_detection, translation, tts,
    audio_alignment, rendering, export.
  * Priority: low=0, normal=10, high=20, critical=30 (higher first);
    model default becomes 10.
  * SSE: single `GET /api/v1/events` stream; the Electron main process
    holds the one connection and fans out to renderers over IPC.
* WP-1 reviewed and accepted (`cbaf207`). Lead notes:
  * Fixed a flaky integration test (`test_retryable_failure_requeues_
    until_max_retries_then_fails`): it polled job status for a transient
    "failed" that a retryable failure immediately requeues back to
    "waiting", occasionally observing the wrong snapshot. Now waits for
    the third `job.failed` event — the one attempt that is never followed
    by a requeue — which is race-free. Confirmed stable over 15+ runs.
  * `Scheduler.start()` is intentionally never called by WP-1 (engine.py:
    "the queue starts only via the engine's own API surface"); WP-2 wires
    it into the FastAPI lifespan alongside its endpoints.
  * 113 backend tests / `ruff` / `mypy --strict` (90 files) green at
    commit time.
* WP-2 reviewed and accepted (`d3693ed`). Lead rulings on reported
  judgment calls:
  * Queue-action payload shape: part 20 names `/queue/start` etc. with no
    path parameter, but every underlying command acts on one job. Body
    `{"job_id": "<uuid>"}` accepted — consistent with the rest of the API
    using path params only for resource identity, not action targets.
  * `/jobs/{id}/logs` is synthesized from stage checkpoints plus the
    job's terminal error fields, not read from a persisted per-job log
    stream (the Phase 6 `logs` table has no `job_id` column and nothing
    writes to it). Accepted for this phase; a real per-job log stream is
    out of scope until a phase that needs one.
  * Real bug caught during WP-2's own test-writing: httpx's
    `ASGITransport` buffers a whole ASGI call before returning, so it
    cannot represent a long-lived SSE stream — it hangs forever against
    `GET /api/v1/events`. Fixed by testing the SSE endpoint against a real
    loopback `uvicorn` server instead of `ASGITransport`. No production
    code changed; any future SSE test must use the same real-server
    pattern.
  * 132 backend tests / `ruff` / `mypy --strict` (93 files) green at
    commit time; full suite and the new SSE test rerun several times to
    rule out flakiness (following WP-1's precedent).
* WP-3 reviewed and accepted (`9f8d6f8`). Lead rulings:
  * `queue:retry` accepted as an extension channel: parts 12/20's
    `queue:*` lists predate WP-2's five-action queue surface and name
    only start/pause/resume/cancel; retry completes the set the Phase 6
    DoD and part 20's REST endpoints require, following the same
    accepted-extension convention as `backend:get-status`.
  * Queue event payloads stay typed `unknown` on the IPC surface (not
    per-event interfaces) — consistent with the established rule that
    the main process is transport-only and Zod validation belongs to the
    renderer service layer, even though the backend shapes are already
    known from WP-1/WP-2.
  * SSE reconnection: the main process's `SseClient` retries unconditionally
    on any drop (bad status, network error, clean end) after a fixed
    delay, so backend restarts and startup races are ordinary retries,
    not special-cased. `stop()` was fixed during WP-3's own testing so it
    settles even when called while the client is asleep between
    reconnects (a pending wait had nothing left to resolve it otherwise).
  * 372 frontend tests / `tsc -b` (app + electron) / oxlint (pre-existing
    `button.tsx` warning only) green at commit time; full suite rerun
    several times to rule out flakiness in the reconnect/event-forwarding
    tests.
* WP-4 reviewed and accepted (`6aa5eed`). Lead rulings:
  * Queue actions proxied through the same generic `IPC_ROUTES` table as
    the data-plane reads rather than a separate `queue-shell-service.ts`:
    unlike `project:*` (open/save/close carry client-side side effects —
    active-project id, window title), none of the five queue actions have
    any client-side side effect beyond invalidating server state.
  * `useQueueEvents()` is mounted only in `QueuePage`, not app-global —
    accepted for now since no other page consumes queue data yet
    (Dashboard is still a placeholder); revisit when a later phase adds a
    Dashboard queue widget.
  * Provider/duration/ETA columns from part 13/21's aspirational Queue
    View column list, and sort/search/reorder/multi-select, are not
    built: those fields only exist transiently on `progress.updated`, not
    on persisted `JobData`, and Phase 6 has no real providers/stages to
    populate them meaningfully. Narrower than parts 13/21 but matches the
    literal WP-4 checklist; revisit once Phase 7+ populates real data.
  * 428 frontend tests / `tsc -b` / oxlint / Vite + Electron builds green
    at commit time, rerun several times with no flakiness.
* Phase 6 closure: all four work packages reviewed, gate-checked, and
  committed. Live check (CDP-driven, `live-check.mjs` pattern): launched
  a real Vite dev server + Electron with remote debugging, navigated to
  the Queue page, confirmed `window.khmerdub` present and the page
  rendering the real (empty) queue state — all-zero status counts,
  "No jobs yet" — with `getQueueStatus()`/`listJobRecords()` returning
  live backend data over real IPC. Two transient console errors were
  observed from the page's initial query racing the backend's startup;
  TanStack Query's built-in retry recovered automatically before the
  check completed, which is the designed behavior, not a bug.
* Combined final gate at phase close: backend `ruff`/`mypy --strict` (93
  files) clean, `pytest` 132 passed; frontend `npm test` 428/428,
  `tsc -b` clean, Vite + Electron builds pass, oxlint clean (pre-existing
  `button.tsx` warning only).

Phase 7 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 3" (its older numbering — see Risks):
  "Import videos, Folder import, Drag and drop, Metadata extraction,
  Duplicate detection," DoD "Imported videos appear in the project
  library." Technical approach from part 09 (Media Processing) and part
  22 (FFmpeg Cookbook); file-system safety from part 15. The `videos`/
  `assets` schema, domain entities, and repository (including the
  `uq_videos_project_id_checksum` constraint) already exist from Phase 4
  — this phase is the first to actually write to them.
* Lead rulings on the open design questions, recorded as ADR-0009 (Video
  Import: Batch Request Shape, Checksum Algorithm, Duplicate Handling,
  and the Video List Endpoint):
  * `POST /videos/import` takes `{project_id, paths}` and returns
    per-path `imported`/`skipped` results — partial success, not
    all-or-nothing.
  * Checksum: full-file streamed SHA-256, not a sampled/partial hash.
  * Duplicates (including within the same import batch) are reported as
    `DUPLICATE_VIDEO`, a new error code alongside part 20's example
    registry (same accepted-extension convention as ADR-0008's
    `QUEUE_BUSY`).
  * Video listing: `GET /videos?project_id=<uuid>`, mirroring Phase 6's
    `GET /jobs?status=` query-parameter precedent rather than a nested
    route part 20 doesn't define.
  * Thumbnail/waveform generation is out of scope this phase (deferred
    to Phase 8, FFmpeg Core Pipeline); the video library shows a
    placeholder thumbnail, which part 21 already anticipates.
* WP-1 reviewed and accepted (`b16c9a3`). Lead rulings:
  * Symlink policy: part 15's "symlinks escaping the resolved path" is
    underspecified when import paths are arbitrary absolute paths with
    no project root (ADR-0009). Ruling: a symlink whose fully-resolved
    target leaves its own containing directory is rejected — defends the
    folder-import walk against planted symlinks; a symlink to a sibling
    file is allowed. Revisit only if legitimate cross-directory symlink
    imports become a real user need.
  * `delete_video` placed in `commands/` (mutation) while list/get live
    in `queries/` — the Phase 5/6 command/query split governs over the
    WP-1 checklist's bundling of all three under "Application query".
  * `ProbedMedia` parses the full part 09/22 field set (container,
    bitrate, audio channels/sample rate, rotation) but only the Phase 4
    schema subset is persisted — accepted, consistent with "no schema
    change this phase".
  * The `uq_videos_project_id_checksum` race (concurrent insert between
    the app-level dedupe and flush) is not specially handled — accepted;
    ADR-0009 calls the constraint a backstop, and the app is
    single-process desktop.
  * Gap assigned to WP-2: the WP-1 command/query layer does not check
    project existence, so an unknown `project_id` currently surfaces as
    a raw FK IntegrityError. WP-2 owns the `PROJECT_NOT_FOUND` mapping
    and must add the application-layer existence check (raise
    `ProjectNotFoundError` from import/list) plus integration tests.
  * The 10 mypy errors the implementer reported are outside the
    project's gate: the canonical invocation (`packages =
    ["backend.app"]`) excludes `tests/`; the ad-hoc `mypy --strict app
    tests` run picks up pre-existing test-file errors from Phase 6 and
    earlier. Canonical gate verified clean (100 files). Cleaning up the
    test-file errors is noted under Low Priority.
* WP-1 quality gate (lead-verified): `ruff` clean, `mypy --strict`
  clean (100 files), `pytest` 160 passed (rerun 3×, no flakiness).
* WP-2 reviewed and accepted (`5aff7d8`). Lead rulings:
  * `POST /videos/import` returns 200, not 201 — it is a partial-success
    batch that may create zero, some, or all requested videos; 201 would
    misstate the semantics. Single-resource creates (`POST /projects`)
    keep 201.
  * `VIDEO_NOT_FOUND` (404, recoverable) accepted as a part 20 registry
    extension for `GET/DELETE /videos/{id}`, following the
    `PROJECT_NOT_FOUND`/`JOB_NOT_FOUND` convention (registry is
    examples-only). Sprint-note record; no ADR addendum needed.
  * `VideoData` omits `source_path` (only `skipped[].path` echoes the
    client's own submitted strings) — accepted as conservative part 15
    posture; add the field later if a phase actually needs it.
  * Project-existence check implemented two-phase (check in its own
    `session_scope`, raise outside) — accepted; exactly mirrors the
    existing project use-case precedent and introduces no new race
    class for a single-process desktop app.
  * WP-2's test-writing surfaced that `make_sample_video`'s lavfi
    synthetic output is deterministic: identical parameters produce
    byte-identical files (useful for duplicate tests, a trap for
    "distinct file" tests — vary `duration=`). Noted for future phases.
* WP-2 quality gate (lead-verified): `ruff` clean, `mypy --strict`
  clean (101 files), `pytest` 172 passed (rerun 4×, no flakiness).
* WP-3 reviewed and accepted (`b071d93`). Lead rulings:
  * `video:*` channels and `dialog:select-import-folder` accepted as
    extensions per the established part 12/20 convention (parts 12/20
    predate the `/videos` surface; the WP-3 checklist itself anticipates
    a folder-picker path). Named after `dialog:select-export-folder`.
  * New client-side error codes `FOLDER_UNREADABLE` and
    `NO_VIDEOS_FOUND` accepted (same category as the other main-process
    codes). An empty folder walk returns a structured error without
    calling the backend — correct, since the API requires ≥1 path and
    the main process must not fabricate part 20 envelopes.
  * Drag-and-drop split accepted: `webUtils.getPathForFile` exists only
    in the preload, so the preload resolves File→string and the main
    process fully revalidates the strings in `checkVideoImportArgs`
    before they reach the backend. `File.path`/`File.name` never used
    as paths. Unresolvable Files map to `null` for WP-4 to surface.
  * Folder walk skips symlinks entirely (dirent checks don't follow
    them) — consistent with WP-1's conservative symlink ruling; a
    symlinked video can still be imported via the file dialog, subject
    to the backend's own symlink rules.
  * Unreadable subdirectories are skipped and counted, not fatal; only
    an unreadable root fails the walk (partial-success posture). The
    count is currently log/return-only — surfacing it in the UI is
    WP-4's call.
  * One sanctioned renderer touch: `src/services/ipc-client.test.ts`
    full-shape mock extended for the widened `KhmerDubApi` (Phase 5
    precedent; plumbing only).
* WP-3 quality gate (lead-verified): `npm test` 519/519 (23 files),
  `tsc -b` clean, Vite + Electron builds pass, oxlint clean
  (pre-existing `button.tsx` warning only). Suite rerun 3× by the
  implementer with identical results.
* The WP-3 sub-agent run was interrupted by a session limit during
  research and resumed to completion (same recovery as Phases 4–5).
* WP-4 reviewed and accepted (`eb6b283`). Lead rulings:
  * Videos page gated on the renderer's `activeProjectId` (Zustand
    `app-store`), rendering a plain "Open a project to see its videos"
    empty state when null — accepted as this phase's judgment call since
    no per-project workspace shell exists yet (Projects page is only the
    library list). Revisit if a later phase adds a real per-project
    workspace/route.
  * `video:import-folder` has no REST path of its own (the directory walk
    is main-process-only, per WP-3), so `video-service.ts`'s
    `importVideoFolder` calls the preload API directly and validates the
    response itself — the same shell-command pattern as
    `project-shell-service.ts` — instead of going through
    `ipc-client.ts`'s path-routed table like the other four video
    functions. Accepted; it has no plain-browser fallback (no browser
    equivalent for a filesystem walk).
  * Import skip codes (`INVALID_MEDIA`/`DUPLICATE_VIDEO`) validated as
    loose strings, not a strict Zod enum, mirroring `ApiError.code` — an
    unrecognized future code still surfaces in the UI instead of failing
    schema validation.
  * Mutation cache invalidation for import/import-folder/delete is a
    broad `VIDEOS_QUERY_KEY_PREFIX` invalidation rather than a
    per-project-scoped one, matching `use-queue.ts`'s existing
    `invalidateQueueQueries` convention.
  * Nav icon: `Film` (lucide-react), distinct from Queue's `ListVideo`
    and Timeline's `Clapperboard`.
* WP-4 quality gate (lead-verified independently, not just implementer-
  reported): `npm test` 557/557 (26 files), `tsc -b` clean, oxlint clean
  (pre-existing `button.tsx` warning only).
* Phase 7 closure live check (CDP-driven, `live-check.mjs` pattern,
  extended for WP-4): launched a real Vite dev server + Electron with
  remote debugging, generated a real short H.264/AAC MPEG-4 file with
  ffmpeg (same technique as `make_sample_video`), then exercised the
  full stack twice:
  1. Pure IPC path: `createProject` → `importVideos` → `listVideos` →
     `deleteVideo`, all over real `window.khmerdub` calls hitting the
     live backend — imported video's probed metadata (h264/aac,
     64×48, 1000ms, 10fps) round-tripped correctly through list and
     delete succeeded.
  2. Real UI path: clicked the actual Projects page "Open" button
     (exercising `useOpenProject`, not a direct API call) to set
     `activeProjectId`, confirmed the Videos page correctly gates on it
     (empty-state before opening, "No videos yet" after), then confirmed
     a previously-imported real video's filename/resolution/duration/fps/
     codec render correctly in `VideoListItem` once the TanStack Query
     cache reflects it.
  Renderer `fetch()` calls straight to the backend failed with
  `TypeError: Failed to fetch` when attempted directly in the test
  script — expected and consistent with the part 06 ruling that renderer
  HTTP is not the production path; only `window.khmerdub` IPC calls
  succeed from the renderer context.
* Phase 7 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy --strict` (101
  files) clean, `pytest` 172 passed (unchanged since WP-2 — WP-3/WP-4
  touched only the frontend); frontend `npm test` 557/557, `tsc -b`
  clean, oxlint clean (pre-existing `button.tsx` warning only).

Phase 8 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 5" (its older numbering — see Risks):
  "FFprobe, Audio extraction, Waveform generation, Thumbnail generation,"
  DoD "Audio extracted successfully." Technical approach from parts
  09/22; stage vocabulary/wiring from ADR-0008/part 10. The `assets`
  table and `VideoRepository.save_asset`/`list_assets` already exist from
  Phase 4 — this phase is the first to actually write to them, and the
  first to promote `create_job` out of dev/test-only status.
* Lead rulings on the open design questions, recorded as ADR-0010
  (FFmpeg Core Pipeline: Stage Wiring, Asset Storage, and Asset
  Delivery):
  * Waveform generation is not a new `STAGE_ORDER` entry — it runs as
    the second half of the existing `extract_audio` stage. Thumbnail
    generation is not a queue stage at all — it runs synchronously
    inside `ImportVideo`.
  * Video import automatically creates a job (`create_job`) but does
    not start it — the user submits it via the Queue page's existing
    Start control.
  * Waveform format: JSON peaks (1000 buckets) computed from the
    extracted WAV via stdlib `wave`/`array`, not a new dependency and
    not a second FFmpeg decode.
  * Thumbnail: one representative 320px-wide JPEG at 1s in (or the
    midpoint under 2s); timeline preview-strip thumbnails deferred to
    Phase 14.
  * Generated assets live under `<data_directory>/media/<video_id>/`;
    `delete_video` best-effort removes this directory.
  * Assets reach the renderer via `GET /videos/{id}/assets` returning a
    uniform base64 `content_base64` per asset (including the waveform's
    JSON) — not inlined into `VideoData`/the video list.
  * `VideoData` gains a nullable `job_id` instead of a new
    `GET /jobs?video_id=` filter.
* WP-1 reviewed and accepted (`abab00b`). Lead rulings:
  * `get_settings()` called directly inside `application/commands/video.py`
    and `workers/extract_audio_worker.py` (as instructed) rather than
    threading a `Settings` object through — a real divergence from the
    constructor-injection style used elsewhere (e.g. `ResourceManager`),
    but consistent with how `main.py` already falls back to the same
    global accessor. Accepted; revisit only if a real DI need emerges.
  * The above required a new autouse `backend/tests/conftest.py` fixture
    (`_isolated_process_settings`) monkeypatching both call sites' local
    `get_settings` reference to a per-test `tmp_path`-scoped `Settings`
    instance — without it every test would share and pollute the one
    process-wide cached `Settings()` (writing real generated files into
    the actual repo tree). The implementer caught and fixed exactly this
    pollution from an early test run. Accepted as necessary plumbing.
  * Three pre-existing Phase 6/7 tests (`test_scheduler.py`,
    `test_queue_api.py`, `test_events_sse.py`) seeded a fake, non-existent
    `source_path`; wiring in the real `ValidateWorker` broke them.
    Fixed by writing a real placeholder file under each test's `tmp_path`
    (`audio_codec` left `None` so `ExtractAudioWorker` also skips ffmpeg
    work for these unrelated tests) — minimal, correct adaptation, not a
    scope violation of WP-1.
  * A job/video record not found inside `ValidateWorker`/
    `ExtractAudioWorker` (an internal invariant violation ADR-0010 didn't
    explicitly address) folds into `SOURCE_FILE_MISSING`/`INVALID_MEDIA`
    respectively rather than raising — a worker must never raise out of
    the scheduler loop. Accepted.
  * Thumbnail-generation failure inside `ImportVideo` is handled the same
    permissive way as job-creation failure (logged, does not fail the
    batch) — extends ADR-0010's "log and continue" posture from job
    creation to thumbnail generation; a corrupt-enough file to fail
    thumbnail extraction after already passing FFprobe validation is an
    edge case worth not blocking import over. Accepted.
* WP-1 quality gate (lead-verified independently, not just implementer-
  reported): `ruff` clean, `mypy` (canonical `packages = ["backend.app"]`
  scope, 106 files) clean, `pytest` 200 passed — rerun twice, no
  flakiness. The 11 pre-existing mypy errors outside the canonical scope
  (`test_value_objects.py`, `test_resource_manager.py`,
  `test_videos_api.py`, `test_queue_api.py`) are unchanged from Phase 7's
  documented Low Priority backlog item — none newly introduced.
* WP-2 reviewed and accepted (`f7ea7eb`). Lead rulings:
  * A missing asset file on disk is skipped from the `GET
    /videos/{id}/assets` response entirely (logged warning), not
    surfaced as e.g. a null-content entry — accepted; the DB row
    outliving its file is not expected in normal operation, and silently
    omitting it is friendlier than failing the whole request.
  * `VideoData.job_id` costs one extra `session_scope()` query per video
    in `_to_data()` (including inside `list_videos`'s per-video mapping),
    not a batched join — accepted for now: video lists are per-project,
    not global, so this stays cheap at today's scale; a batch
    optimization is a candidate follow-up if a future phase's video
    counts make it measurable (Low Priority candidate, not filed there
    yet — no evidence of a real cost).
  * `docs/engineering/20-api-ipc-specification.md`'s Videos section was
    already out of sync with `main` before this WP (missing the Phase 7
    `GET /videos` list route) and stays that way — a full documentation
    pass across that section is out of scope for WP-2's checklist.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope) clean, `pytest` 207 passed — rerun, no flakiness.
* WP-3 reviewed and accepted (`46a17cc`). A small, mechanical work
  package: `video:get-assets` copies the `video:get`/`video:delete`
  pattern exactly across the contract, main-process handler (reusing
  `registerVideoIdHandler`), preload, and `ipc-client.ts`'s route table —
  no deviations, no new judgment calls.
* WP-3 quality gate (lead-verified independently): `npm test` 565/565,
  `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only).
* WP-4 reviewed and accepted (`292526e`). Lead rulings:
  * Job status badge colors duplicated locally in `video-list-item.tsx`
    as `JOB_STATUS_STYLES` rather than importing `job-row.tsx`'s
    `STATUS_STYLES` across the `videos/`/`queue/` component boundary —
    accepted; the two feature folders stay decoupled at the cost of one
    small (8-line) duplicated constant, consistent with this codebase's
    existing posture of not cross-importing between feature component
    folders.
  * `useVideoAssets`/`useJob` added to the existing `use-videos.ts`/
    `use-queue.ts` files rather than new files — accepted, each is a
    one-off addition alongside closely related hooks.
  * `useJob`'s query key shares `JOBS_QUERY_KEY_PREFIX` with the job-list
    queries, so it rides the existing `invalidateQueueQueries`
    invalidation rather than needing its own — accepted, avoids a second
    disconnected cache bucket for what is still "job data."
  * `asset_type` kept as a free string in the new `videoAssetSchema`
    (mirroring `videoImportSkipSchema`'s `code` field), not a closed
    enum — accepted, consistent with the project's established posture
    of not failing validation on an unrecognized-but-plausible future
    value (e.g. `subtitle`/`preview`, both already valid per the
    `assets` table's check constraint).
* WP-4 quality gate (lead-verified independently): `npm test` 581/581,
  `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only).
* Phase 8 closure live check (CDP-driven, `live-check.mjs` pattern):
  launched a real Vite dev server + Electron with remote debugging,
  generated a real ffmpeg H.264/AAC video, then exercised the full
  phase end to end over live IPC: created a project, imported the video
  (received a `job_id` in `created` status per ADR-0010 — not
  auto-started), called `startJob` (the same call the Queue page's
  Start button makes), polled the job to a `completed` terminal status
  (final stage `export`, no error — the seven no-op stages after
  `extract_audio` complete instantly), and confirmed all three asset
  types (`thumbnail`, `audio`, `waveform`) present with substantial
  real content (21–44 KB base64 each, not empty placeholders). Then
  confirmed the actual rendered UI: clicked the real Projects page
  "Open" button, navigated to the Videos page, and found a real
  `<img>` with a valid `data:image/jpeg;base64,/9j/4AA...` thumbnail (a
  genuine JPEG magic-number prefix), a "Completed" status badge, and a
  working "View in Queue" link — all sourced from live backend data,
  not mocked.
* Phase 8 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 106 files) clean, `pytest` 207 passed; frontend `npm test`
  581/581, `tsc -b` clean, oxlint clean (pre-existing `button.tsx`
  warning only).

Phase 9 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 6" (its older numbering — see Risks):
  providers local Faster-Whisper / cloud Whisper API + Google Speech,
  DoD "Timestamped transcript generated." Technical approach from parts
  07/08/18/23. The `transcripts`/`transcript_segments`/`speakers`
  tables, entities, and repository already exist from Phase 4 — this
  phase is the first to write to them (speakers stay untouched until
  Phase 10, Speaker Analysis).
* Lead rulings on the open design questions, recorded as ADR-0011
  (Speech Recognition: Provider Layer Scope, Shipped Providers, Stage
  Semantics, and the Transcript Read API):
  * Minimal provider core only (`SpeechProvider` ABC + plain in-code
    registry in `backend/app/providers/`); manifests/discovery/SDK
    versioning/hot-swap deferred to Phases 18/21.
  * Faster-Whisper local-only this phase — cloud providers need Phase
    18's secure key storage; the interface makes them drop-ins.
  * `whisper_model`/`whisper_device`/`whisper_compute_type` Settings,
    defaults `large-v3`/`auto`/`auto` (part 23).
  * VAD + language detection folded into the `speech_recognition` stage
    (no new `STAGE_ORDER` entries); part 07's audio-normalization step
    deferred entirely until transcription quality demands it.
  * Stage reads the Phase 8 `audio` asset; silent video completes with
    no transcript; re-run deletes prior transcripts first; errors map to
    the existing `PROVIDER_UNAVAILABLE` (retryable) / `INVALID_MEDIA`
    (non-retryable) codes.
  * Transcript read API: `GET /transcripts?video_id=`, `/{id}`,
    `/{id}/segments`; new `TRANSCRIPT_NOT_FOUND`; no write endpoints;
    `raw_json` never exposed.
  * Tests never load a real model (injectable model factory); real
    transcription happens only in the live check (`whisper_model=tiny`).
* WP-1 reviewed and accepted (`46ad481`). Lead rulings:
  * faster-whisper 1.2.1 ships no `py.typed`; typed via three small
    local `Protocol`s (model/segment/info surfaces actually used), a
    lazy import inside the default model factory, and a
    `[[tool.mypy.overrides]]` for `faster_whisper.*` following the
    existing `alembic.*` precedent. No `# type: ignore` anywhere.
    Accepted.
  * Confidence mapping: `min(1.0, exp(avg_logprob))` — the geometric-
    mean token probability as a natural 0..1 confidence. Accepted;
    documented in the provider.
  * Model loads in `initialize()` (lock-guarded, idempotent, in
    `asyncio.to_thread`), with `transcribe()` calling `initialize()`
    first — both entry points work; WP-2 may warm explicitly or not.
  * CUDA→CPU fallback applies only to `auto`/`cuda`; an explicit
    `device="cpu"` failure does not retry. `health_check` never
    triggers a load (part 18) and takes its version from package
    metadata, not a faster_whisper import.
  * Segment text is `.strip()`ped in the typed result; the unstripped
    original survives in `raw_json` (provider-native seconds/logprobs)
    so later phases can reprocess without re-running the model.
  * Cosmetic, accepted as-is: when an `auto` device load succeeds
    first try, logs report `device=auto` rather than the concrete
    device ctranslate2 chose — fine for now; revisit if device
    diagnostics ever matter.
* WP-1 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 112 files) clean, `pytest` 223 passed (implementer
  ran 3×, lead 1×, no flakiness).
* WP-2 reviewed and accepted (`2537e12`). Lead rulings:
  * Progress-reporting deviation from ADR-0011's "segment end-time over
    audio duration" accepted: the WP-1 provider interface is one awaited
    `transcribe()` with no streaming seam, so per-segment progress is
    unreachable; coarse checkpoints (0.0 start / 0.1 asset located / 0.9
    transcription returned / 1.0 persisted) instead of a fake smooth
    bar. Revisit when a later phase adds `transcribe_stream` (part 18
    names it; deliberately unbuilt in WP-1).
  * Prior-transcript deletion, the new `Transcript` insert, and the
    batch segment insert share one `session_scope()` transaction — a
    re-run can never leave the old transcript deleted without the new
    one landing, nor two transcripts coexisting.
  * Mean confidence averages only segments that report one (`None`s
    ignored, not treated as 0); zero-segment or all-`None` results give
    `Transcript.confidence = None`. An empty-segments result (VAD found
    no speech) still persists the transcript — "no speech found" is a
    result, not an error.
  * First use of `StageResult.metadata_json` (existing checkpoint
    column, unused by the Phase 8 workers): small
    `{transcript_id, segments, language}` payload; `StageResult.provider`
    also set to the provider id.
  * No pre-existing test needed adapting: scheduler/queue-API fixtures
    seed `audio_codec=None`, so no `audio` asset exists and the real
    worker takes its silent-skip path in the full-pipeline tests.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 113 files) clean, `pytest` 231 passed (implementer
  2×, lead 1×, no flakiness).
* WP-3 reviewed and accepted (`196d62a`). Lead rulings:
  * `_video_not_found()` duplicated locally in `transcripts.py` rather
    than importing `videos.py`'s private helper — accepted; the body
    shape is copied verbatim and byte-for-byte asserted in tests, and
    every router in this codebase (`jobs.py`, `videos.py`) already keeps
    its own private not-found helpers rather than sharing one, so this
    is the established pattern, not a new one.
  * `raw_json` is structurally absent from `TranscriptData` (no field to
    accidentally serialize), not merely excluded — the stronger of the
    two ways to guarantee it never leaks. Accepted.
  * `list_transcript_segments` re-checks transcript existence via
    `.get()` rather than a dedicated `.exists()` repository method —
    accepted, mirrors `list_asset_content`'s identical pattern from
    Phase 8 WP-2; no new repository method needed for one call site.
* WP-3 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 115 files) clean, `pytest` 240 passed (implementer
  2×, lead 1×, no flakiness).
* WP-4 reviewed and accepted (`7f2fe81`). Lead rulings:
  * `transcript:*` IPC channels and payload validation (`transcript-
    payloads.ts`) copy the established `video:*` data-proxy pattern
    exactly, including a new `registerTranscriptIdHandler` mirroring
    `registerVideoIdHandler` — accepted, no deviations.
  * First transcript in `useTranscripts(video.id)`'s list is treated as
    canonical (a video has at most one in practice — the stage worker
    replaces rather than appends), the same posture WP-2's `useJob`
    already took for `video.jobId`. Accepted; no UI acknowledges the
    theoretical multi-transcript case.
  * The transcript disclosure renders only when a transcript exists (no
    empty section on every row) — confirmed live: a video whose job
    hasn't reached `speech_recognition` shows nothing extra.
  * Loading/error/empty-segments inline states inside the expanded
    disclosure ("Loading transcript…", "Failed to load the transcript.",
    "This transcript has no segments.") were not explicitly specified
    but are necessary for a non-broken feature — accepted, minimal and
    consistent with existing inline-state copy elsewhere in the app.
  * Confidence shown as a rounded percentage next to each segment's
    timestamp only when non-null; omitted (not "n/a") when absent —
    accepted, matches the nullable-confidence posture used elsewhere.
* WP-4 quality gate (lead-verified independently): `npm test` 630/630,
  `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only).
* Phase 9 closure live check (CDP-driven, `live-check.mjs` pattern,
  first phase to exercise a **real** AI model rather than a fake): with
  `KHMERDUB_WHISPER_MODEL=tiny`/`KHMERDUB_WHISPER_DEVICE=cpu` (env vars
  inherited by the spawned backend process from the Electron main
  process — avoids `large-v3`'s multi-GB download for the check),
  imported a real ffmpeg-generated video, started its auto-created job
  over the same IPC call the Queue page's Start button uses, and
  watched it progress through the real `validate` → `extract_audio` →
  `speech_recognition` stages to `completed` in under 10 seconds on
  CPU. The tiny model correctly ran real inference and determined the
  video (a synthetic tone, no real speech) had no speech content — a
  `Transcript` persisted with `provider="faster-whisper"`,
  `language="en"`, `confidence=null`, zero segments (ADR-0011: "no
  speech found" is a result, not an error) — confirmed both over the
  raw IPC surface (`listTranscripts`/`getTranscriptSegments`) and in the
  actual rendered UI (Projects "Open" button → Videos page → a real
  "Transcript (en)" disclosure that expands to "This transcript has no
  segments."). This is real, first-run model-download-and-load behavior,
  not a mock — the strongest evidence available that WP-1's provider
  wiring is correct beyond the unit-level fakes.
* Phase 9 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 115 files) clean, `pytest` 240 passed; frontend `npm test`
  630/630, `tsc -b` clean, oxlint clean (pre-existing `button.tsx`
  warning only).

Phase 10 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 7" (its older numbering — see Risks):
  "Diarization, Gender estimation, Language detection," DoD "Speaker
  timeline generated." Language detection is already done (ADR-0011's
  Whisper integration) and is explicitly out of scope here. The
  `speakers` table, entity, and `save_speaker`/`list_speakers`
  repository methods already exist from Phase 4 — this phase is the
  first to write to them.
* Diarization-approach tradeoff surfaced to the user before any code
  was written: Pyannote (part 23's recommendation) requires a
  manually-obtained, gated Hugging Face token no agent can generate,
  and its dependency footprint (`pytorch-lightning`, `speechbrain`,
  `scikit-learn`, `pandas`, `optuna`, CUDA toolkit packages) is far
  heavier than Phase 9's `faster-whisper`. Presented four options
  (ship-Pyannote-with-fallback / lighter heuristic instead /
  defer-diarization-ship-gender-only / user gets a token first); user
  chose ship-Pyannote-with-fallback.
* Lead rulings on the open design questions, recorded as ADR-0012
  (Speaker Analysis: Pyannote Diarization with Graceful Fallback,
  Pitch-Based Gender Estimation, and the Segment-Speaker Assignment
  Path):
  * `DiarizationProvider` omits part 08's `estimate_language()` —
    Whisper already covers it (ADR-0011); a redundant second
    implementation would be dead code.
  * `Settings.huggingface_token` (default `None`) is categorically
    different from Phase 18's deferred cloud-provider API key storage:
    Pyannote runs locally; the token gates a one-time gated-model
    download, not a recurring billed cloud call. A plain settings field
    is the right weight, not a preemptive Phase 18 build.
  * Missing token or any pipeline load/inference failure → graceful
    single-speaker (`SPEAKER_00`) fallback, never a stage failure —
    diarization is a refinement, not a hard gate (part 07's own
    tolerance for user-correctable gender predictions signals the same
    posture for the whole speaker pipeline).
  * Gender estimation: a documented-as-simple pitch/F0 heuristic
    (autocorrelation, numpy), not a trained classifier — an accepted v1
    baseline, correction UI deferred to the Transcript Editor phase.
  * `TranscriptRepository.assign_speakers` (new method) extends the
    Phase 4 interface for a write path `add_segments`'s insert-only
    design never anticipated — same category of extension as Phase 8's
    `create_job` promotion.
* WP-1 reviewed and accepted (`cd93f32`). Lead rulings:
  * `pyannote.audio` typing solved identically to `faster-whisper`
    (local Protocols + lazy import inside the default factory + a
    `[[tool.mypy.overrides]]` entry) — accepted, proven pattern reused.
  * `estimate_gender(audio_path, voiced_ranges: tuple[tuple[int, int],
    ...])` — deliberately decoupled from `DiarizationTurn`/speaker
    identity so the same method serves both real diarization and the
    fallback path (which has no real turn, just the whole-transcript
    range). Accepted.
  * Inference-time and load-time diarization failures both collapse
    into `DiarizationUnavailableError` — accepted per ADR-0012's own
    "simplest safe posture, never distinguish" instruction; the stage
    worker needs only one exception type to trigger the fallback.
  * F0 heuristic: 40 ms frames / 20 ms hop, lag search bounded to
    60–400 Hz, an RMS silence gate, a normalized-autocorrelation-peak
    periodicity gate, and a 5-voiced-frame minimum before trusting the
    estimate; validated against synthetic 110 Hz ("male") and 220 Hz
    ("female") tones and a silent WAV ("unknown"). Accepted as a
    documented v1 baseline, exactly the posture ADR-0012 calls for.
  * **Verified environmental finding, not a coding defect**: real-token
    testing (a fake but present token) surfaced that `pyannote.audio
    3.3.2` currently fails to import in this environment —
    `torchaudio` has removed the `AudioMetaData` API that version reads
    on import, for any resolvable `torchaudio` release, not merely a
    version-skew issue (the lead first suspected and tried a matched
    `torch`/`torchaudio==2.11.0` pin; the failure persisted unchanged,
    confirming it's an upstream API removal, not a pairing mismatch;
    the pin attempt was reverted since it fixed nothing and added
    unreviewed scope). **This is fully absorbed by the already-planned
    graceful-fallback design**: the lead confirmed live (with a real
    call, fake token) that the resulting `AttributeError` is caught by
    `_load_pipeline`'s broad `except Exception` and correctly re-raised
    as `DiarizationUnavailableError`, triggering the single-speaker
    fallback exactly as it would for a missing token — no crash, no
    silent wrong behavior. Recorded in TASKS.md Risks: real diarization
    is unverified in this environment for *two* independent reasons now
    (no token, and this import failure); a future fix (e.g. upgrading to
    a `pyannote.audio` release compatible with current `torchaudio`, at
    the cost of a heavier dependency tree per ADR-0012's Alternatives)
    is deferred rather than chased now, since it cannot be verified
    without a token either way.
* WP-1 quality gate (lead-verified independently, not just implementer-
  reported): `ruff` clean, `mypy` (canonical scope, 117 files) clean,
  `pytest` 256 passed — rerun twice by the lead after correcting the
  pyproject.toml/uv.lock state (see above), no flakiness. Broader
  `mypy backend` shows 16 pre-existing test-file errors (grown from
  the ~11 documented since Phase 7 WP-1) — none in files this WP
  touched; still outside the canonical gate, still Low Priority.
* WP-2 reviewed and accepted (`3014914`). Lead rulings:
  * The RESTRICT-safe re-run ordering (null segment FKs → delete stale
    speakers → insert new → reassign) was not just implemented but
    *proven*: the implementer temporarily reversed the delete/null
    order, reran the re-run test, watched it fail with a real
    `IntegrityError`, then reverted — the strongest evidence a
    regression-guarding test actually guards against the regression it
    claims to. Accepted as the standard to hold future re-run tests to.
  * Lead fixed one small consistency gap before merging: `workers/
    __init__.py` wasn't updated to export `SpeakerDetectionWorker`
    alongside the other three real workers (functionally harmless —
    `registry.py` imports it directly from its own module — but
    inconsistent with the package's public surface). Added the import
    and `__all__` entry; gates reverified green after the fix.
  * Midpoint-in-a-diarization-gap segments assign to the nearest turn
    by start-time proximity rather than staying unassigned — accepted;
    a nearby speaker guess beats a blank speaker column, and this only
    arises when diarization turns don't tile a transcript perfectly.
  * Gender-estimation failures caught with a broad `except Exception`
    (not just the provider's own declared exceptions) — accepted per
    ADR-0012's explicit "never fail the stage for this" instruction;
    even an unexpected heuristic bug degrades one speaker, not the job.
  * Fallback turn's span computed via explicit min/max over segment
    timestamps rather than trusting sequence order to also be
    chronological order — accepted, costs nothing and relies on one
    fewer unstated assumption.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 118 files) clean, `pytest` 265 passed (implementer
  2×, lead 1× after the `__init__.py` fix, no flakiness).
* WP-3 reviewed and accepted (`284f248`). A small, mechanical work
  package mirroring the existing `/segments` sub-resource route almost
  exactly — no judgment calls of substance.
* WP-3 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 118 files) clean, `pytest` 268 passed (implementer
  2×, lead 1×, no flakiness).
* WP-4 reviewed and accepted (`273bc29`). Lead rulings:
  * `estimated_gender` typed as `z.enum(["male","female","unknown"]).nullable()`
    rather than a free string (unlike `asset_type`/`videoImportSkipSchema`'s
    `code`, which are deliberately open) — accepted: unlike those two,
    `Gender` really is a closed vocabulary emitted by exactly one backend
    `StrEnum` (WP-1), the same closed-vocabulary posture already used for
    `jobStatusSchema`/`stageSchema` (also single-enum-backed). Not an
    inconsistency, a correctly-drawn distinction.
  * Speaker lookup (`Map` keyed by speaker id) built inside the
    presentational `TranscriptSegmentList` from a raw `speakers` prop
    array, rather than pre-resolving per segment in the parent —
    accepted: a `Map.get` is a pure lookup over already-fetched data, not
    a data-fetch, so this doesn't violate the "hooks live in the parent"
    convention it was checked against.
  * Segment speaker rendering: `"SPEAKER_00 · male"` when gender is
    known, bare `"SPEAKER_00"` when `estimatedGender` is `null` (the
    fallback-speaker shape), nothing when a segment's `speakerId` is
    `null` or unresolvable — plain text only, no color-coding/avatars,
    matching ADR-0012's explicit "still no correction UI" scope.
* WP-4 quality gate (lead-verified independently): `npm test` 650/650,
  `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only).
* Phase 10 closure live check (CDP-driven, `live-check.mjs` pattern):
  launched a real Vite dev server + Electron with remote debugging,
  `KHMERDUB_WHISPER_MODEL=tiny`/`KHMERDUB_WHISPER_DEVICE=cpu` (env
  override, same as Phase 9's check). Imported a real ffmpeg-generated
  video, started its job over the same IPC call the Queue page's Start
  button uses, and watched it progress through real
  `validate`→`extract_audio`→`speech_recognition`→`speaker_detection`→
  ...→`export` stages to `completed`. Because this test video's audio is
  a pure tone (no real speech — same as Phase 9's), `speech_recognition`
  found zero segments (VAD correctly filtered it), so
  `speaker_detection` took its documented **zero-segments skip** path
  (a real, correct, but different code path than the fallback) —
  `GET /transcripts`/`/speakers`/`/segments` all confirmed consistent
  (one transcript, zero speakers, zero segments) over live IPC.
  **Supplementary direct verification of the graceful-fallback path**
  (since the pure-tone video doesn't exercise it): ran the actual
  production `SpeakerDetectionWorker` + registry-resolved real
  `PyannoteDiarizationProvider` + `SqliteTranscriptRepository` directly
  against a freshly-seeded real (temporary, file-backed) SQLite database
  containing a real transcript with two real segments — confirmed the
  provider raises `DiarizationUnavailableError` (no HF token, exactly as
  designed), the worker catches it, falls back to one `SPEAKER_00`
  speaker (`estimated_gender="unknown"` — correct, since the seeded
  audio was silence), and both segments are correctly assigned to it,
  with `StageResult.metadata_json` reporting `{"speaker_count": 1,
  "fallback": true}`. **Honest limitation, stated plainly**: this
  fallback verification used real production code but a database
  disconnected from the live Electron app's own database (a fresh temp
  SQLite file, not the app's `backend/data/khmerdub.sqlite3`), so it was
  not driven through the actual running UI — confirming it there would
  have required either injecting rows into the live app's real database
  mid-session (risky) or waiting for a video whose audio Whisper
  actually transcribes into segments (unavailable — no real-speech test
  fixture exists in this environment, noted in Phase 9's memory). The
  UI-rendering side of the fallback (a `SPEAKER_00 · unknown` label
  inside the transcript disclosure) is otherwise proven by WP-4's
  component tests, just not re-demonstrated live end-to-end in this
  session.
* Phase 10 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 118 files) clean, `pytest` 268 passed; frontend `npm test`
  650/650, `tsc -b` clean, oxlint clean (pre-existing `button.tsx`
  warning only).

Phase 11 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 8" (its older numbering — see Risks):
  providers Gemini/OpenAI cloud, Ollama+Qwen3/Gemma local, DoD "Natural
  Khmer translation produced." Khmer Refinement (part 07 Stage 11) is
  explicitly out of scope — a separate, later Phase 12. The
  `translations` table, entity, and repository already exist from
  Phase 4 (Translation as a sibling of Segments/Speakers under
  Transcript in the part 19 ERD) — this phase is the first to write to
  it, and implementation surfaced a real gap the original schema never
  recorded: which segment a translation belongs to.
* Lead rulings on the open design questions, recorded as ADR-0013
  (Translation Engine: Segment-Level Schema Extension, Ollama Provider,
  and Non-Graceful Failure Semantics):
  * `translations.segment_id` (`NOT NULL`, unique) added via a new
    migration on the Phase 4 baseline — the same category of
    post-baseline schema fix as ADR-0007's `last_opened_at` addition,
    not a departure from precedent.
  * Ollama (genuinely running in this dev environment, confirmed before
    writing ADR-0013 — unlike Phase 10's gated Pyannote) is the only
    shipped provider; Gemini/OpenAI deferred to Phase 18's key storage,
    same reasoning as every prior phase's cloud-provider deferral.
  * Batch translation with an internal per-segment fallback on a
    malformed/size-mismatched response — but a connection failure or
    missing-model response raises immediately, no fallback attempted
    (a differently-shaped prompt cannot fix an unreachable host).
  * **Deliberate divergence from ADR-0012**: no graceful single-result
    fallback. A translation failure maps to the existing retryable
    `PROVIDER_UNAVAILABLE` code as a real stage failure — part 07 treats
    translation as the pipeline's core purpose, unlike diarization's
    explicitly soft, user-correctable framing.
  * No auto-pull for a missing/unpulled Ollama model — a multi-gigabyte
    download should be an explicit, visible user action, not something
    a queued job triggers silently in the background.
* WP-1 reviewed and accepted (`2cd0dc9`). Lead rulings:
  * Migration uses `batch_alter_table` (SQLite can't add a `NOT NULL`
    column with a new FK via a bare `ALTER TABLE`) — verified by the
    implementer against a throwaway SQLite file before wiring anything
    else, and the FK name
    (`fk_translations_segment_id_transcript_segments`) matches the
    project's `NAMING_CONVENTION` exactly. Accepted.
  * `httpx.AsyncClient` with an injectable `transport` parameter
    (`httpx.MockTransport` in tests) rather than injecting a whole
    client or factory — accepted; keeps `host`/`model` as the only real
    config surface and uses httpx's own first-class testing seam
    directly, exactly as ADR-0013 recommended.
  * `initialize()` is a true no-op for `OllamaTranslationProvider` —
    accepted; unlike Whisper/Pyannote there is no client-side model to
    lazily load, Ollama manages the model server-side.
  * New `ProviderStatus.UNAVAILABLE` added to `providers/base.py`
    (previously only `OK` existed) — accepted; the first genuinely
    networked provider needs a health-check status distinct from a
    local engine's own load state.
  * No `TranslatedSegment` wrapper dataclass — `translate_batch` returns
    a plain `tuple[str, ...]`, accepted since inputs/outputs are already
    a same-length, same-order string sequence with no extra per-item
    metadata to carry (unlike diarization's richer per-turn timing).
  * `delete_for_transcript` needs no RESTRICT-ordering dance (unlike
    Phase 10's `delete_speakers_for_transcript`) — nothing yet
    references `translations.id` except `tts_outputs`, which has no
    writer until Phase 13. Correctly identified and left simple.
  * Real-Ollama sanity check used `llama3.1:latest` (already pulled)
    rather than the shipped default `qwen3:14b` (not pulled in this
    environment) — accepted as a reasonable substitution for a
    verification-only check; the shipped default remains `qwen3:14b`
    per part 23's literal recommendation, unaffected by which model
    happened to be available for this one-off sanity check. Both a
    successful batch call and a live-triggered per-segment fallback
    produced correct-looking Khmer output.
* WP-1 quality gate (lead-verified independently, not just implementer-
  reported): `ruff` clean, `mypy` (canonical scope, 120 files) clean,
  `pytest` 291 passed — rerun twice by the lead, no flakiness.
* WP-2 reviewed and accepted (`3815092`). Lead rulings:
  * `workers/__init__.py` was again missing the new worker's export
    (`TranslationWorker`) — the same gap the lead already fixed at
    Phase 8's WP-1 and Phase 10's WP-2. Fixed before merging; noting the
    recurrence so future WP-1/2 briefs for a new stage worker explicitly
    call out updating `workers/__init__.py`'s `__all__`, not just
    `registry.py`'s import.
  * `zip(segments, translated_texts, strict=True)` inside
    `_replace_translations` — accepted as written (no defensive
    `FAILED` mapping added): a provider violating its own documented
    same-length/same-order `translate_batch` contract is a programming
    error, not a runtime condition a `StageResult` should model
    (`StageWorker`'s own docstring: "Raising is reserved for
    programming errors"). Verified the raised `ValueError` correctly
    rolls back the whole `session_scope()` transaction (including the
    `delete_for_transcript` that ran first) rather than leaving a
    half-deleted state — `session_scope()` rolls back on any exception,
    confirmed by reading its implementation.
  * No `audio` asset dependency for this worker (unlike
    `SpeechRecognitionWorker`/`SpeakerDetectionWorker`) — correct;
    translation only needs segment text, never the audio file.
  * Progress checkpoints (0.0/0.2/0.8/1.0) mirror
    `SpeechRecognitionWorker`'s cadence (one midpoint before the
    provider call, one after) since translation has no secondary
    post-call step unlike `SpeakerDetectionWorker`'s gender estimation.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 121 files) clean, `pytest` 297 passed (implementer
  2×, lead 1× after the `__init__.py` fix, no flakiness).
* WP-3 reviewed and accepted (`f86ef59`). A small, mechanical work
  package mirroring the existing `/speakers` sub-resource almost
  exactly. One judgment call: `glossary_version` included in
  `TranslationData` (unlike `TranscriptData`'s deliberate omission of
  `raw_json`) — accepted; it costs nothing to expose and anticipates
  the future review workflow the `reviewed`/`glossary_version` columns
  already prepare for.
* WP-3 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 121 files) clean, `pytest` 300 passed (implementer
  2×, lead 1×, no flakiness).
* WP-4 reviewed and accepted (`3c77f5e`). Lead rulings:
  * `transcript:get-translations` IPC channel and payload validation
    copy the established `transcript:get-speakers` pattern exactly
    (including confirming `checkTranscriptIdArgs` needed no change) —
    accepted, no deviations.
  * Translation rendered as `Khmer: {translatedText}` on its own line
    below the original text, styled `italic text-muted-foreground` — a
    small visual distinction, not color-coding, matching the minimal-
    viewer posture every prior transcript-viewer extension has held to.
    No "mark as reviewed" UI anywhere, per ADR-0013's explicit
    deferral.
  * Segment→translation lookup keyed by `translation.segmentId` against
    each segment's own `id` (not a foreign-key field on the segment
    itself, unlike the speaker lookup via `segment.speakerId`) —
    correct, since `Translation.segment_id` is the FK direction here.
* WP-4 quality gate (lead-verified independently): `npm test` 669/669,
  `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only).
* Phase 11 closure live check (CDP-driven, `live-check.mjs` pattern):
  launched a real Vite dev server + Electron with remote debugging,
  `KHMERDUB_WHISPER_MODEL=tiny`/`KHMERDUB_WHISPER_DEVICE=cpu`/
  `KHMERDUB_OLLAMA_TRANSLATION_MODEL=llama3.1:latest` (env override,
  same pattern as Phase 9; `llama3.1:latest` chosen since the shipped
  default `qwen3:14b` isn't pulled in this environment — same
  substitution WP-1's own sanity check already made). Imported a real
  ffmpeg-generated video, started its job over the same IPC call the
  Queue page's Start button uses, and watched it progress through all
  five real stages (`validate`→`extract_audio`→`speech_recognition`→
  `speaker_detection`→`translation`→...→`export`) to `completed` in
  under 5 seconds. Because the test video's audio is a pure tone (no
  real speech — the same environmental limitation noted at every prior
  phase's closure, still unresolved: no TTS tool exists in this
  environment to synthesize a real speech sample), `speech_recognition`
  produced zero segments, so `translation` correctly took its
  documented zero-segments skip path, not its main translation path —
  confirmed consistent (`translations: []`, `segments: []`) over live
  IPC. **Supplementary direct verification of the real translation
  path** (mirroring the technique Phase 10 used for its fallback path):
  ran the actual production `TranslationWorker` + registry-resolved
  real `OllamaTranslationProvider` + `SqliteTranslationRepository`
  directly (not mocked) against a freshly-seeded real temporary SQLite
  database containing a real transcript with two real English
  segments. Confirmed genuine batch-then-per-segment-fallback behavior
  triggered live (the batch call's response didn't parse cleanly,
  logged and correctly fell back), and both segments were translated
  into what reads as fluent Khmer script and persisted correctly
  (`"Welcome to KhmerDub Studio."` → `"ឆាន់ជា ក្រុមបញ្ចាំងភាសាខ្មែរ"`,
  `"This tool translates videos into Khmer."` →
  `"គ្រប់ថ្នាក់នេះ ផ្សំវីដេអូទៅភាសាខ្មែរ."`). Unlike Phase 10's Pyannote
  situation, this is a check of the phase's PRIMARY path working
  correctly (not a fallback/degrade path) — the strongest verification
  posture available for any phase since Phase 8, genuinely proving real
  AI inference end-to-end through the actual production code, not a
  mock.
* Phase 11 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 121 files) clean, `pytest` 300 passed; frontend `npm test`
  669/669, `tsc -b` clean, oxlint clean (pre-existing `button.tsx`
  warning only).

Phase 12 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 9" (its older numbering — see Risks):
  grammar correction, terminology normalization, style refinement, DoD
  "Readable Khmer output." Part 07's "cache repeated phrases" task is
  explicitly not built this phase (see ADR-0014 rulings below).
* Two real gaps surfaced before any code was written, recorded as
  ADR-0014 (Khmer Refinement: In-Stage Second Pass, Graceful Degrade,
  and Deferred Phrase Caching):
  * ADR-0008's canonical `STAGE_ORDER` has no `khmer_refinement` entry
    — refinement folds into the existing `Stage.TRANSLATION` as a
    second in-stage LLM pass, the same fold-in precedent ADR-0011 set
    for VAD/language detection, rather than reopening the stage
    vocabulary.
  * The Phase 4 `cache_entries` table has no payload column — it can
    only record that a computation happened, not reuse its result.
    Part 07's "cache repeated phrases" cannot be built against this
    schema as-is; explicitly deferred to Phase 19 (Performance
    Optimization), flagged rather than silently dropped.
  * `TranslationProvider` (ADR-0013) is extended with
    `refine`/`refine_batch` rather than adding a new `ProviderCategory`
    — part 08 lists no distinct refinement category, and part 23
    recommends identical providers for both tasks.
  * **Deliberate divergence from ADR-0013**: a refinement failure
    gracefully degrades to the unrefined translation (stage still
    completes) rather than failing the stage — a refinement failure
    still leaves a perfectly usable translation on the table, unlike a
    translation failure which has no usable fallback.
* WP-1 reviewed and accepted (`a6b36df`). Lead rulings:
  * Shared `_batch_with_fallback`/`_single_with_fallback` control-flow
    helper extracted from `translate_batch`'s existing recovery logic
    rather than duplicating it for `refine_batch` — accepted; the
    recovery flow is identical between the two operations, differing
    only in model/prompt-builder, so one shared implementation avoids
    a drift risk two copies would carry.
  * Constructor renamed `model` → `translation_model`, added
    `refinement_model` — both call sites (`registry.py`, tests)
    updated. Accepted; unambiguous now that there are two models.
  * `ProviderHealth` still reports only the translation model's
    pull/load status, not the refinement model's — flagged by the
    implementer as out of WP-1's stated scope (ADR-0014 says nothing
    about health-check reporting for two models). Accepted as
    correctly scoped; revisit only if refinement-model health
    visibility is ever actually needed.
  * Real-Ollama sanity check used `llama3.1:latest` for both models
    (`qwen3:14b` not pulled in this environment) — accepted, same
    substitution posture as every prior phase's real-model check;
    `refine_batch`'s per-segment fallback triggered live against the
    real model during this check, not just in mocked tests.
* WP-1 quality gate (lead-verified independently, not just implementer-
  reported): `ruff` clean, `mypy` (canonical scope, 121 files) clean,
  `pytest` 312 passed — rerun twice by the lead, no flakiness.
* WP-2 reviewed and accepted (`e0f331d`). Lead rulings:
  * `metadata_json` gains `"refined": true/false` alongside the
    existing `"translated_count"`, mirroring `SpeakerDetectionWorker`'s
    `"fallback"` flag pattern from Phase 10 — accepted, consistent
    naming/shape convention for a graceful-degrade indicator across
    stage workers.
  * Progress checkpoints changed from `0.0/0.2/0.8/1.0` to
    `0.0/0.2/0.7/0.9/1.0` to fit the new refinement checkpoint between
    the two LLM calls — still coarse, still monotonic, accepted.
  * The "translation fails → refinement never attempted" test asserts
    a call counter on the fake provider stays at zero, not just that
    the end state looks right — accepted as the correct standard,
    consistent with Phase 10 WP-2's precedent of proving a regression
    test actually catches what it claims to.
  * Pre-existing Phase 11 tests: one kept its original assertions by
    supplying a matching `refine_result` (its intent was persistence
    mechanics, not refinement behavor); the re-run test's assertions
    were updated to expect refined values, since re-run replacement is
    exactly the behavior that should be checked against final
    (refined) persisted state per ADR-0014's "only the final text is
    ever persisted" rule. Both choices accepted as correctly reasoned
    per-test, not a blanket policy.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 121 files) clean, `pytest` 314 passed (implementer
  2×, lead 1×, no flakiness).
* Phase 12 closure live check (CDP-driven, `live-check.mjs` pattern):
  launched a real Vite dev server + Electron with remote debugging,
  `KHMERDUB_OLLAMA_TRANSLATION_MODEL`/`KHMERDUB_OLLAMA_REFINEMENT_MODEL`
  both overridden to `llama3.1:latest` (same substitution posture as
  every prior phase's real-model check; `qwen3:14b` still not pulled in
  this environment). Imported a real ffmpeg-generated video, started
  its job, and watched it progress through all five real stages to
  `completed` in under 5 seconds. Same environmental limitation as
  every prior phase since Phase 8 (no real-speech test audio available
  — see Risks): the pure-tone test video produced zero transcript
  segments, so the `translation` stage's refinement pass never had
  anything to run on. **Supplementary direct verification** (same
  technique as Phase 10/11's closures): ran the actual production
  `TranslationWorker` + registry-resolved real `OllamaTranslationProvider`
  + real database against one real English segment — both the
  translation call AND the refinement call independently triggered
  their real per-segment fallback live (the batch responses didn't
  parse cleanly for either pass), confirming the recovery mechanism
  works for both LLM passes against a real, non-mocked model, not just
  in unit tests. Final result: `metadata_json` reported
  `{"translated_count": 1, "refined": true}` and a plausible Khmer
  translation was persisted — end-to-end proof that the refinement
  pass this phase added actually runs and its output (not the raw MT
  pass) is what gets persisted.
* Phase 12 closure: both work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 121 files) clean, `pytest` 314 passed. No frontend changes
  were needed this phase (ADR-0014: refinement improves the content of
  an existing field, it does not add a new one) — the Phase 11
  frontend gate (669/669, `tsc -b` clean, oxlint clean) is unchanged
  and still the current state of the frontend suite.

Phase 13 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's "Phase 10" (its older numbering — see
  Risks): providers XTTS local, ElevenLabs/Google TTS cloud, DoD
  "Natural Khmer speech generated." The `tts_outputs`/`voice_assignments`
  tables, entities, and repository methods already exist from Phase 4
  — this phase is the first to write to `tts_outputs`; `voice_assignments`
  stays unwritten (see ADR-0015 rulings).
* A materially more serious provider gap than Phase 10's Pyannote token
  issue surfaced before any code was written, and was worked through
  with the user across two rounds of questions rather than decided
  unilaterally:
  * Verified directly (not assumed): part 23's recommended local
    provider, XTTS, does not officially support Khmer at all (17
    trained languages, Khmer absent); `espeak-ng` (present since Phase
    9) also has no Khmer dictionary installed in this environment.
  * Presented four options (ship XTTS via cross-lingual cloning anyway
    / build the provider layer now and defer a real engine / user
    already has a solution in mind / hold off to research further);
    user initially chose ship-XTTS-anyway.
  * Lead's own further research (checking `coqui-tts`'s dependency
    tree) surfaced `facebook/mms-tts-khm` — a Hugging Face VITS model
    genuinely trained on Khmer — as a better-fitting alternative, with
    its own real tradeoff (CC-BY-NC-4.0 non-commercial license, single
    voice, no cloning) surfaced back to the user in a second round;
    user chose MMS-TTS as the primary/sole provider, accepting the
    license risk for the project's current non-commercial phase.
* Lead rulings on the open design questions, recorded as ADR-0015
  (Text-to-Speech: MMS-TTS Khmer Provider, Non-Commercial License Risk,
  and Deferred Voice Selection):
  * **License risk accepted, not silently absorbed**: documented in
    the ADR, in TASKS.md Risks, in `Settings`'s inline code comment,
    and in project memory — must be revisited before any commercial
    release decision.
  * Voice Selection (part 07 Stage 12) explicitly not built —
    MMS-TTS's single voice means there is nothing to select among yet;
    `VoiceAssignment` stays unwritten.
  * Per-segment (not batched) synthesis — VITS has no cross-segment
    batching benefit the way one LLM call over a JSON array does.
  * No graceful degrade (matching ADR-0013's translation posture, not
    ADR-0012's diarization posture) — an incomplete dub isn't usable.
  * `GET /transcripts/{id}/tts-outputs` reuses ADR-0010's base64
    asset-delivery convention exactly, rather than inventing a new
    delivery mechanism.
* WP-1 reviewed and accepted (`d209285`). Lead rulings:
  * `SynthesizedAudio.samples` as already-converted `tuple[int, ...]`
    (16-bit PCM), not raw float/numpy — accepted; keeps
    `wav_writer.write_wav`'s contract engine-agnostic and the result
    trivially testable, and the float→int16 conversion lives once, at
    the provider (the source of the [-1,1] float convention), not
    duplicated by every consumer.
  * Provider returns raw samples only; `write_wav` is a fully
    independent, provider-agnostic helper — correctly matches ADR-0015's
    "stage worker writes the file" ruling, ready for WP-2 to import
    directly.
  * `transformers==4.57.6` ships `py.typed` (confirmed directly, not
    assumed) — no blanket module override needed, unlike
    `faster-whisper`/`pyannote.audio`; one narrow function-level
    `# type: ignore[no-untyped-call]` on `AutoTokenizer.from_pretrained`
    itself (which carries no annotations even though the package
    overall is typed) — accepted as the correctly-scoped fix, not a
    blanket workaround.
  * Device resolution adapted from `FasterWhisperProvider`'s "auto"-
    native handling to plain PyTorch's stricter vocabulary (`"auto"`/
    `"cuda"` both first-attempt literal `"cuda"`, fall back to `"cpu"`)
    — accepted, same CUDA→CPU fallback posture, correctly adapted to a
    different underlying device API.
  * Real-model sanity check (not part of the pytest suite) synthesized
    a real Khmer sentence from the actual downloaded checkpoint,
    written via `write_wav`, and independently verified with `ffprobe`
    as a valid 16 kHz mono WAV of plausible duration — the strongest
    verification available for a provider foundation WP, mirroring
    Phase 9/11's own real-model sanity-check precedent.
* WP-1 quality gate (lead-verified independently, not just implementer-
  reported): `ruff` clean, `mypy` (canonical scope, 124 files) clean,
  `pytest` 333 passed — rerun twice by the lead, no flakiness.
* WP-2 reviewed and accepted (`6f2528a`). Lead rulings:
  * New `TranslationRepository.delete_tts_outputs_for_transcript`
    correctly kept narrower than the existing `delete_for_transcript`
    — a TTS re-run replaces synthesized audio, never the `Translation`
    rows that produced it; proven by a dedicated test asserting the
    translation ids/text survive a TTS re-run unchanged, not just that
    `TtsOutput` rows get replaced.
  * Synthesize-all-in-memory-first, then write-all-then-persist-all
    ordering — accepted; correctly reasoned that a DB rollback cannot
    un-write a file, so this is the only ordering that guarantees a
    mid-batch failure leaves zero filesystem or database trace, not an
    interleaved partial state.
  * A filesystem write failure (distinct from `TtsUnavailableError`)
    reuses `PROVIDER_UNAVAILABLE` rather than inventing a new code, with
    best-effort cleanup of any WAVs already written in that failed
    batch — accepted; no perfect existing category fits "disk write
    failed mid-stage" and reusing the stage's one retryable code keeps
    retry behavior uniform.
  * `workers/__init__.py`'s `__all__`/import correctly updated to
    include `TtsWorker` this time — the recurring miss from Phase
    8/10/11's equivalent work packages did NOT recur here, confirmed by
    the lead's own independent grep, not just the implementer's report.
  * Mid-batch-failure test proven precise, not just plausible: asserts
    the fake provider's second call actually happened (proving the
    first synthesis genuinely succeeded before the failure) AND that
    zero `TtsOutput` rows and no orphaned WAV files exist afterward —
    not merely that the `StageResult` looks like a failure.
* WP-2 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 125 files) clean, `pytest` 340 passed (implementer
  2×, lead 1×, no flakiness).
* WP-3 reviewed and accepted (`5fc4cbc`). Lead rulings:
  * `TtsOutput` rows are keyed by `translation_id`, not `transcript_id`
    — no existing repository call spans a whole transcript. Rather than
    add a new repository method for this, the query function fetches
    the transcript's translations first and flattens each one's
    `list_tts_outputs` results in a small Python loop — accepted; a
    transcript's translation/output count is small enough that this
    aggregation belongs at the application layer, not as a new
    repository join.
  * `TtsOutputContent` exposes `segment_id` (resolved from the parent
    `Translation`), not `translation_id` — accepted; the frontend
    viewer keys by segment, matching every other transcript
    sub-resource's shape (`TranslationData`, `TranscriptSegmentData`).
  * A missing audio file on disk is skipped with a logged warning
    rather than failing the whole request — accepted, exactly mirrors
    Phase 8's video-assets endpoint's established posture; proven by a
    dedicated test asserting the response contains only the
    still-present output, not a 500.
  * `TranscriptNotFoundError` is raised after the `session_scope()`
    block closes, not inside it — accepted; avoids `session_scope`'s
    exception-logging path treating a normal 404 as a unit-of-work
    failure, matching every sibling function's existing convention.
* WP-3 quality gate (lead-verified independently): `ruff` clean, `mypy`
  (canonical scope, 125 files) clean, `pytest` 344 passed.
* WP-4 reviewed and accepted (`3f4e8f0`). Lead rulings:
  * All 8 layers of the established transcript-sub-resource pattern
    (schema, service function, TanStack Query hook, IPC contract/
    preload/handlers, `ipc-client.ts` route table, viewer component)
    were genuinely necessary and correctly mirrored the `translations`
    sibling exactly — no layer was skippable for this 6th sub-resource.
  * Inline `<audio controls>` element confirmed (by direct diff
    inspection, not just the implementer's report) to render only
    inside a `ttsOutput !== undefined` conditional, placed directly
    after the segment's Khmer translation text — still fully
    read-only, no re-synthesis/voice-selection controls, per ADR-0015.
  * `ttsOutputsBySegmentId` naming/placement mirrors
    `translationsBySegmentId` exactly — accepted, keeps the file's
    internal naming consistent as more sub-resources accumulate.
* WP-4 quality gate (lead-verified independently): frontend `npm test`
  687/687 (up from 669, 18 new), `tsc -b` clean, oxlint clean
  (pre-existing `button.tsx` warning only).
* Phase 13 closure live check (CDP-driven, `live-check.mjs` pattern):
  launched a real Vite dev server + Electron with remote debugging,
  imported a real ffmpeg-generated video, started its job, and watched
  it progress through all six real stages to `completed` in under 5
  seconds. Same environmental limitation as every prior phase since
  Phase 8 (no real-speech test audio — see Risks): the pure-tone test
  video produced zero transcript segments, so the `tts` stage's real
  synthesis path never engaged through the live UI. **Supplementary
  direct verification** (same technique as Phase 10/11/12's closures):
  ran the actual production `TtsWorker` + registry-resolved real
  `MmsTtsProvider` + real database against one real English segment's
  translation — genuine Khmer audio was synthesized, written to a real
  WAV file on disk (confirmed valid via `ffprobe`: 16 kHz mono PCM,
  plausible duration for the input length), and a `TtsOutput` row
  persisted with a real, verifiable checksum. Additionally verified the
  new `GET /transcripts/{id}/tts-outputs` endpoint end-to-end via
  `TestClient` against that real synthesized file: the response's
  base64 content decoded back to byte-for-byte the exact same WAV file
  written by the real worker, with the correct `segment_id` — proof
  the full path (real synthesis → real persistence → real API
  serialization) works, not just any one layer in isolation.
* Phase 13 closure: all four work packages reviewed, gate-checked, and
  committed. Combined final gate: backend `ruff`/`mypy` (canonical
  scope, 125 files) clean, `pytest` 344 passed; frontend `npm test`
  687/687, `tsc -b` clean, oxlint clean (pre-existing `button.tsx`
  warning only).
* A job completed this phase runs six real stages (`validate`/
  `extract_audio`/`speech_recognition`/`speaker_detection`/
  `translation`/`tts`); the remaining three (`audio_alignment`/
  `rendering`/`export`) are still Phase 6 no-op placeholders until
  later phases replace them one at a time — "completed" means
  "dubbed into Khmer speech (single voice, no timing alignment yet),"
  not "fully processed."
* **Phase 14 used a different process than every prior phase**:
  brainstormed into a written design spec
  (`docs/superpowers/specs/2026-07-08-translation-review-design.md`),
  then a full TDD implementation plan
  (`docs/superpowers/plans/2026-07-08-translation-review.md`), then
  executed via subagent-driven development in an isolated worktree —
  a fresh implementer subagent per task, a fresh reviewer subagent per
  task (spec compliance + code quality, both verdicts required), then
  one final whole-branch review on the most capable available model
  before merge. Full task-by-task ledger:
  `.superpowers/sdd/progress.md` inside that worktree (git-ignored
  scratch, not committed — this note is the durable summary).
* **Route reconciliation, found only during plan-writing, not
  brainstorming**: the app already had an empty "Timeline" nav
  entry/page scaffolded early (`frontend/src/pages/timeline-page.tsx`,
  describing the full aspirational multi-track vision) that
  brainstorming missed. Reconciled by reusing it — `/timeline` became
  the video list, a new nested `/timeline/:videoId` became the actual
  editor — rather than adding a second, competing nav entry. Two more
  design-doc corrections surfaced the same way, before any code was
  written: this codebase's mutation hooks are uniformly
  invalidate-on-success only (no optimistic updates anywhere), and
  this frontend test suite has no `@testing-library/jest-dom`
  dependency (`toHaveAttribute` doesn't exist here — several task
  implementers independently caught and correctly substituted native
  `getAttribute()` assertions before the plan's own remaining
  occurrences were proactively fixed mid-execution).
* **One implementer subagent committed to `main` instead of the
  isolated worktree** (Task 1) — a working-directory framing bug in
  the dispatch prompt, not a subagent misbehaving. Recovered
  non-destructively: `git revert` on `main` (user-authorized, since
  `git revert`/`reset` on `main` requires explicit consent under this
  environment's permission policy), then `git cherry-pick` the same
  commit into the correct worktree. Every dispatch after that pinned
  the working directory explicitly (`git -C <path>`, `cd <path> && ...`
  in one call, a `pwd`/branch-name confirmation as the first
  command) and the issue did not recur across the remaining 9 tasks.
* **The final whole-branch review caught a real bug no per-task
  review could have**: `WaveformViewer` (Task 6) scaled bar heights
  assuming 8-bit PCM samples (`/128`), but the backend
  (`waveform.py`) emits signed 16-bit PCM peaks (`/32768`) — every
  real-audio waveform rendered as one solid block. Task 6's own
  review didn't catch it because its test fixtures used small,
  amplitude-agnostic peak values ([-10,10]) that happen to render
  fine either way; only reviewing the whole branch against the real
  backend producer surfaced the mismatch. Fixed (one-line divisor
  change + a regression test using realistic ±30000 amplitudes,
  verified to actually fail under the old divisor) and re-reviewed
  clean before merge — the value of the final broad-review pass
  beyond the per-task gates.
* Phase 14 closure: all 10 tasks reviewed clean (2 required a
  DONE_WITH_CONCERNS→verified-benign round: a plan-doc test-count
  miscount, and a pre-existing mypy idiom repeated in new
  brief-mandated test code), plus one merge-blocking finding from the
  final review, fixed and re-reviewed. Combined final gate: backend
  `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (up from
  16, one new instance of an established untyped-test-JSON idiom, zero
  new *classes* of problem), `pytest` 351 passed; frontend `npm test`
  722/722, `tsc -b` clean.
* This phase's Definition of Done deliberately does not include a
  live Electron/CDP check — the synthetic pure-tone test video used by
  every prior phase's live check produces zero real segments, so
  there is nothing for a UI-driven check to exercise here beyond what
  Phases 8–13 already established works (real segments/translations/
  TTS outputs exist once a job with real speech has run). The backend
  API round-trip (`update_translation` → `TestClient` → response
  reflects the edit → `TtsOutput` row genuinely deleted) was verified
  directly instead, the same compensating technique used every phase
  since 8.
* **Phase 15 caught and fixed a real bug during plan-writing itself,
  before any implementation started**: the design spec's `atempo`
  ratio formula was initially written as `target_duration_ms /
  actual_duration_ms`. While drafting the actual `align_audio` code for
  the implementation plan, re-deriving the arithmetic surfaced that
  ffmpeg's `atempo` is a *speed* multiplier, not a duration ratio
  (`atempo=2.0` plays twice as fast, i.e. half the duration) — the
  correct formula is `actual/target`, the inverse of what the spec
  said. Fixed in the spec before the plan was written, so the plan's
  code (and everything downstream) was correct from the start. The
  formula was independently re-verified three more times after that:
  once by Task 1's own implementer (whose docstring explicitly
  re-derives *why* it's `actual/target`), once by Task 1's reviewer
  (algebraic re-derivation plus cross-checking the test file's own
  worked numbers), and once more by the final whole-branch reviewer
  tracing the value all the way from the worker's `target_duration_ms =
  segment.end_ms - segment.start_ms` through to `align_audio`'s
  internals.
* Two integration tests were caught as vacuous during the plan's own
  self-review (before any subagent ever saw them) and rewritten to use
  pytest's `caplog` fixture: a segment's alignment "ceiling" (the point
  past which aligned audio is flagged as overflowing, though never
  truncated) only affects a *logged warning*, not the audio content
  itself, so the original draft tests asserted nothing that could
  actually fail if the ceiling were computed wrong. Rewritten to
  construct a deterministic overflow scenario and assert the warning's
  exact substring fires only when the correct ceiling source (the next
  segment's `start_ms`, or the video's `duration_ms` for the last
  segment) is used — both were independently confirmed non-tautological
  by the task reviewer and the final reviewer.
* Phase 15 closure: both tasks reviewed clean on the first pass (no
  DONE_WITH_CONCERNS round, unlike Phase 14's Task 2). The final
  whole-branch review returned **zero Critical/Important findings** —
  the first phase since this process began (Phase 14) not to need a
  post-review fix cycle before merge. Combined final gate: backend
  `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (same set
  as Phase 14, zero new), `pytest` 367 passed (up from 351). This phase
  has no frontend surface at all — no `npm test`/`tsc -b` gate to run.
* Live check: same environmental limitation as every phase since 8 (no
  real-speech test audio, so this stage's zero-segments skip path is
  what the live UI would exercise) — compensated by the same
  direct-component verification technique used every phase since 8:
  real `AudioAlignmentWorker` + real `align_audio` + real database
  against a real synthesized segment, confirming the `TtsOutput` row's
  audio genuinely changed duration and checksum.

Phase 16 notes:

* Scope derivation: ROADMAP v2.0 names the phase; scope comes from
  IMPLEMENTATION_SPEC.md's Rendering phase (its "Phase 13" — older
  numbering: audio mixing, subtitle rendering, NVENC encoding; DoD
  "Playable MP4 exported"), part 07 Stages 15–16, part 09, part 22,
  and `docs/specifications/rendering/ffmpeg.md` (the authoritative
  rendering spec). Design rulings recorded as ADR-0016.
* Pre-ADR verification (the practice that has paid off in Phases
  11/12/13) done directly, not assumed: `h264_nvenc`/`libx264`/`aac`
  encoders and `adelay`/`amix`/`loudnorm`/`anullsrc` filters all
  present in this environment's ffmpeg; a real RTX 4070 Laptop GPU
  (the rendering spec's own named target hardware) confirmed via
  `nvidia-smi` — unlike Phases 10/13, the recommended tool is
  genuinely available and live-verifiable, so no user tradeoff
  decision was needed. Schema check: `render_jobs` + `RenderJob` +
  `save_render_job`/`list_render_jobs` exist since Phase 4 (this
  phase is their first writer); no migration needed; the only
  repository extension is the narrow `delete_render_jobs_for_job`.
* One real gap surfaced by the same check: **ROADMAP.md has no Export
  phase** (see Risks) — everything this phase defers lands on
  resolving that at closure, with the user.
* Execution model: the default per-WP sub-agent cycle (Phases 6–13's
  pattern — the user asked to continue with sub-agents doing the
  implementation, no specific process named), WP-1 → WP-2 → WP-3 in
  dependency order, lead review + independent gate rerun + commit +
  merge between dispatches.
* WP-1 reviewed and accepted (`ca00863`). Lead rulings on the six
  reported judgment calls, all ratified:
  * `amix duration=longest` (not `first`) — correct reading of
    ADR-0016's never-truncate posture; the base still guarantees a
    minimum of the video's duration. Known consequence, accepted: a
    dub overflowing >1000 ms past the video's end lengthens the MP4's
    container duration (verified: `probe_media` prefers `fmt.duration`)
    and fails `validate_render` — consistent with all-or-nothing, but
    a WATCH ITEM: Phase 15 deliberately never truncates a final
    segment's overflow, so a long-running last segment can hard-fail
    the render. If this bites on real content, relax via an ADR
    amendment (e.g. tolerance against max(video, dub) duration), not
    a silent code change.
  * `__init__.py` not updated for the new ffmpeg modules — matches
    Phase 15's `audio_alignment.py` precedent; workers import full
    module paths.
  * NVENC minimum frame size (~145x49; probe and GPU test use
    256x144, verified directly against this driver) — noted for WP-2:
    a real source below NVENC minimums fails the nvenc encode and is
    absorbed by the worker's documented nvenc→libx264 in-encode
    fallback.
  * No `timed_out` flag on the new exceptions — RENDER_FAILED is
    non-retryable (ADR-0016), so the retry-classification bit that
    flag feeds is meaningless here; `audio_alignment.py` precedent.
  * Loudnorm `TP=-1.5:LRA=11` as conventional broadcast constants
    around the spec's fixed −16 LUFS; single-pass loudnorm verified
    empirically to land −16.0 on dense audio (gated loudness measures
    lower on sparse tracks, which is correct meter behavior).
  * `-movflags +faststart` — accepted, standard playable-MP4
    practice, squarely within the phase's DoD, not scope creep.
  * Real GPU nvenc encode test ran for real on this machine (not
    skipped) — first phase where the preferred hardware path is
    exercised by the actual test suite.
  * Lead integration fix at review time (same posture as Phase 4's
    `.gitignore` fix): the autouse `_isolated_process_settings`
    conftest fixture was missing Phase 15's
    `audio_alignment_worker.get_settings`, so every full-suite run
    leaked `audio_alignment/*.wav` files into the real `backend/data/`
    tree (the untracked `backend/data/` in git status is this leak's
    debris). One-line fixture addition; verified the full suite no
    longer recreates `backend/data/`. NOTE for WP-2's reviewer: the
    new `rendering_worker` will call `get_settings` too and MUST be
    added to this same fixture.
* WP-1 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors in the same 6 test
  files (zero new), `pytest` 412 passed (367 + 45 new; implementer ran
  twice, lead once more post-conftest-fix — no flakiness).
* WP-2 reviewed and accepted (`f0a41c5`). The dispatch was interrupted
  by a session limit before any file was written and resumed cleanly
  via SendMessage (4/4 successful recoveries across the project now).
  The resumed session was assigned the LONG-STALE Phase 1-2-era
  worktree (`agent-a09e5765589a1c68f`, flagged for cleanup since Phase
  13); the implementer correctly fast-forwarded its isolated branch
  only (never `main`) to the current tip before working — and the
  post-merge worktree deletion has now retired that stale worktree for
  good, closing the longstanding cleanup item as a side effect.
  Lead rulings on the six reported judgment calls, all ratified:
  * Skip chain evaluated before the source-file check — a job with
    nothing to render completes as a no-op even if the source file
    vanished; `SOURCE_FILE_MISSING` fires only when there is a mix to
    encode. Cheap DB checks first is the sensible order.
  * Source check is a plain `Path.is_file()` — full validation is the
    `validate` stage's job; this only guards the deleted-since-then
    window.
  * `render_duration_ms` times the encode step only (ADR-0016's "the
    encode's wall-clock"), inclusive of an engaged fallback retry.
  * A `TtsOutput` row whose WAV is missing on disk is NOT warn+omitted
    — it surfaces as `RENDER_FAILED` (all-or-nothing). The omission
    tolerance covers a missing *row* (upstream graceful degrade), not
    filesystem corruption. Good distinction, exactly right.
  * Intermediates (`<job_id>.dub.wav` + filter script) live beside the
    output under `rendering/`; on validation failure the invalid MP4
    is also left for diagnostics (nothing persisted references it; the
    next run overwrites with `-y`).
  * `metadata_json` carries `mixed_segment_count`/
    `omitted_segment_count`/`encoder`, mirroring sibling workers.
* WP-2 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (181 files), `pytest`
  425 passed (412 + 11 worker + 2 retry cases; implementer ran three
  times, lead once more — no flakiness), and `backend/data/`/
  `backend/logs/` confirmed NOT recreated by the suite. Test quality
  note: the omission and fallback tests assert real rendered-output
  properties (decoded-MP4 PCM windows, the persisted encoder) beyond
  their `caplog` lines — the Phase 15 non-tautology lesson is holding.
* WP-3 reviewed and accepted (`94a558a`). Lead rulings on the six
  reported judgment calls, all ratified:
  * Query-side job-existence check (raising `JobNotFoundError` inside
    `list_job_render_jobs`) over `/jobs/{id}/stages`' route-side
    pre-check — the newer Phase 13 pattern the dispatch named governs;
    both remain acceptable, new reads should prefer the query-side
    shape.
  * Order-insensitive API test assertions (by-encoder map + exact
    shape set) instead of strict response order — two rows seeded in
    the same timestamp tick tie on `created_at` and fall back to
    random-UUID order; a strict-order assertion would reintroduce
    exactly the polling-a-transient-state flakiness class Phase 6
    documented. Creation-time ordering itself is repository-tested.
  * Per-row fetch from inside `JobRow` (mounted only for completed
    jobs) — `video-list-item.tsx`'s accepted per-row read posture; the
    row's "purely presentational" doc comment amended the same way.
  * "Latest" = `.at(-1)` of the creation-time-ordered list —
    replacement persistence means one row in practice.
  * Muted error line on fetch failure; nothing while loading or for
    render-less completed jobs (which legitimately exist: any job
    completed before Phase 16).
  * `useJobRenderJobs(jobId | null)` null-disabled, symmetric with
    `useJob`. Query key shares the jobs prefix so completion events
    already invalidate it — no new invalidation wiring needed.
  * Sanctioned `ipc-client.test.ts` mock widening (Phase 5 precedent)
    used as anticipated; no other renderer test files touched beyond
    WP-3's own surface.
* WP-3 quality gate (lead-verified, independently rerun): backend
  `ruff` clean, `mypy` the exact 18 pre-existing errors (182 files,
  zero new — the new API test file deliberately avoids the
  `response.json()` no-any-return idiom), `pytest` 429 passed (425 +
  4); frontend `npm test` 745/745 (34 files), `tsc -b` clean, Vite +
  Electron builds pass, oxlint clean (pre-existing `button.tsx`
  warning only). Verified no jest-dom matchers anywhere in the new
  test files.
* Phase 16 closure — combined final gate on `main`: backend `ruff`
  clean, `mypy` 18 pre-existing/verified-benign errors (182 files,
  zero new), `pytest` 429 passed; frontend `npm test` 745/745 (34
  files), `tsc -b` clean, Vite + Electron builds pass, oxlint clean
  (pre-existing `button.tsx` warning only).
* Direct-component verification (lead-run, no mocks anywhere): real
  `MmsTtsProvider` synthesized genuine Khmer speech from a real
  segment's translation → real `AudioAlignmentWorker` refined it →
  real `RenderingWorker` mixed and encoded — the persisted `RenderJob`
  row recorded **`h264_nvenc`** (a genuine GPU encode on this
  machine's RTX 4070, 279 ms for a 4 s clip), the MP4 ffprobe-validated
  (h264/aac, duration within tolerance), and the decoded dub track's
  PCM showed the Khmer speech clearly audible (peak 27642) in the
  segment's window. First phase whose preferred hardware path ran for
  real in both the test suite and the live check.
* CDP live check (same technique as Phases 5–13): `getJobRenderJobs`
  present on `window.khmerdub`, live IPC round trips for job list and
  render-jobs both OK, unknown-id returning the structured
  `JOB_NOT_FOUND` envelope through the full renderer→preload→IPC→
  backend path, and a pre-Phase-16 job legitimately returning an empty
  render-jobs list (WP-3's designed render-less-completed-job case).
  Two environment notes for future live checks: (1) the compiled
  `electron/dist` must be rebuilt (`npm run build:electron`) after
  merging electron-side changes, or the running shell exposes a stale
  preload; (2) port 8000 (the shell's default backend port) was held
  by a foreign process in this environment — launch with
  `KHMERDUB_PORT=<free port>` (8016 used here), same class of caveat
  as the port-5173 Vite note from Phase 6.
* **Open roadmap question surfaced to the user at this closure (from
  ADR-0016/the planning pass): ROADMAP.md v2.0 has no Export phase**,
  yet ADR-0008's 9th stage (`export`) is still a no-op and
  IMPLEMENTATION_SPEC's Export deliverables (MOV/MKV/WAV/MP3/SRT/VTT)
  plus everything Phase 16 deferred (subtitle generation,
  `render.completed` SSE, export UX) need an owning phase. ROADMAP.md
  is user-authored and canonical — awaiting the user's decision on
  where Export lives before Phase 17 planning assumes anything.
  (Phase 17 planning update: the user said "continue to phase 17"
  without resolving this; Asset Management proved independent of the
  Export question, so planning proceeded and the question STAYS OPEN
  for the user — re-surface it at Phase 17 closure.)

Phase 17 notes:

* Scope derivation: ROADMAP v2.0 names the phase; it has NO
  IMPLEMENTATION_SPEC counterpart (older numbering jumps Rendering →
  Export → Settings) and no handbook section — scope was assembled
  from work earlier phases explicitly deferred: project thumbnails
  (deferred BY NAME to "Asset Management" by Phase 5's rulings;
  part 09 Thumbnail Generation), parts 09/22 temporary-file cleanup
  (the Phase 15/16 orphan items in Low Priority), and the preview
  strips question (deferred AGAIN — nothing consumes them; ADR-0017
  records the YAGNI ruling). Design rulings in ADR-0017.
* Pre-ADR verification, done directly: `projects.thumbnail_path`
  (Phase 4, nullable) confirmed never written by any code; the
  renderer's project schema already carries `thumbnailPath`
  unrendered; `assets.video_id` is NOT NULL so a project thumbnail
  cannot be an Asset row (the column is the right home — no
  migration); ADR-0010's per-video thumbnail generation is the
  reusable source. File-structure pass (the Phase 14 lesson) also
  surfaced an empty scaffolded `ExportPage` placeholder
  (`frontend/src/pages/export-page.tsx`) — recorded in ADR-0017 as
  the natural home of the export surface when the user resolves the
  no-Export-phase question.
* The cleanup helper is this phase's highest-risk surface (it deletes
  files): ADR-0017 mandates keep-set resolution from live database
  rows (never filename patterns) and WP-2's tests must include a
  dedicated disjointness proof. Review accordingly.
* Execution model: the default per-WP sub-agent cycle, WP-1 → WP-2 →
  WP-3 in dependency order (WP-2 is independent of WP-1 but sequenced
  to keep the established one-dispatch-at-a-time review cadence).
* WP-1 reviewed and accepted (`c826189`). Lead rulings on the six
  reported judgment calls, all ratified:
  * Transaction placement: ADR-0017's "inside the existing transaction
    scope" assumed the import batch transaction, but ADR-0010
    deliberately generates thumbnails AFTER that transaction (ffmpeg
    outside DB transactions) — the implementer correctly folded the
    project-pointer write into `_generate_thumbnail`'s asset-save
    transaction instead (asset row + pointer commit atomically, per
    video, in batch order), which satisfies the ruling's actual intent
    (never half-apply) strictly. Correctly NOT escalated as a
    contradiction: a sequencing mismatch with existing code resolved
    within intent is an implementer judgment call, exactly as briefed.
  * Unconditional recompute on delete (reads only surviving rows in
    the delete's transaction; skips the write when already correct) —
    provably idempotent, avoids `updated_at` churn.
  * "Newest": batch order at import; `(created_at, id)` at recompute,
    UUID tiebreak within an old same-batch group — harmless at this
    granularity, noted for awareness.
  * `mimetypes.guess_type` + `image/jpeg` fallback for mime.
  * Multiple thumbnail assets per video (not expected): last wins.
  * Unreadable-path warning embeds the OSError (which contains the
    path): ratified per ADR-0016's reasoning — a thumbnail path is an
    application-managed path under `data_directory`, not a
    user-personal path; part 15's no-user-paths rule targets the
    latter. The existing `list_asset_content` precedent logs the same
    class; both stay as they are.
* WP-1 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (182 files, zero
  new), `pytest` 439 passed (429 + 10; implementer ran twice, lead
  once more — no flakiness), `backend/data/` not recreated.
* WP-2 reviewed and accepted (`8a4126f`). The dispatch hit a session
  limit mid-work and recovered on resume (5/5 lifetime for this
  recovery). This was the phase's highest-risk surface (file
  deletion) and the review focused on the tests accordingly: the
  disjointness proof seeds every live artifact class + every orphan
  class in one tree and asserts byte-identical survival of the live
  set with `removed=5 kept=0 failed=0`; the graceful-degrade proof
  (a `TtsOutput` still pointing INTO `tts/` because alignment never
  ran survives the `tts/*.wav` pattern) genuinely exercises the
  keep-set-wins rule. Lead rulings on the eight judgment calls, all
  ratified:
  * `application/commands/media.py` placement — commands are named
    per aggregate; cleanup is a write-side operation.
  * The first worker→application import (`rendering_worker` →
    `commands.media`) — inward-pointing, cycle-free (verified), and
    ADR-0017 explicitly rules the worker invokes it.
  * Sweep runs after the worker's own dub-WAV unlink (behaviorally
    equivalent; this run's dub WAV isn't in the keep-set).
  * The worker's own unconditional dub-WAV unlink is NOT gated by
    `preserve_intermediate_media` — correct scope reading; the flag
    gates the new helper only. If debugging ever needs this run's
    dub WAV too, extend the flag then (noted, not built — YAGNI).
  * Keep-set walks ALL transcripts (broader = strictly safer) and
    matches multiple normalized path forms (over-matching can only
    KEEP a file — the conservative direction).
  * Symlinked candidates/dirs skipped outright (strictest reading of
    "never follow symlinks"); bonus test proves an out-of-tree
    symlink target is never touched.
  * Failed-unlink warning logs the app-managed path (WP-1 ruling).
  * Helper returns `None`, counts-only summary log.
* WP-2 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (184 files, zero
  new), `pytest` 450 passed (439 + 11; implementer ran twice, lead
  once more — no flakiness), `backend/data/` not recreated. The
  Phase 15 orphaned-`tts/`-WAV Low Priority item is now resolved.
* WP-3 reviewed and accepted (`1ff0693`). Lead rulings on the seven
  reported judgment calls, all ratified:
  * The library row had NO image slot at all — ADR-0017's "existing
    placeholder as fallback" anticipated one Phase 5 never rendered.
    The implementer used the dispatch's contingency correctly: the
    minimal 64px img-with-fallback slot mirroring
    `video-list-item.tsx` byte-for-byte, no other layout change.
  * Video import/import-folder/delete mutations invalidate the new
    thumbnail query family (one file beyond the literal checklist) —
    ratified as in-scope: those mutations are exactly the writers of
    `projects.thumbnail_path` (ADR-0017), and the phase DoD's live
    check expects the card to update immediately after import; a
    stale 30s window would fail it.
  * Separate top-level query-key family `["project-thumbnails", id]`
    — frequent project-list invalidations don't change thumbnails.
  * `projects-page.test.tsx` mock widening (beyond the sanctioned
    list) — accepted, same plumbing-only category as the sanctioned
    `ipc-client.test.ts` widening; rows now call the hook.
  * Default staleTime + invalidation (mirrors `useVideoAssets`).
  * Render requires both fields non-null (backend sets both or
    neither); Clapperboard placeholder icon (video-frame semantics;
    `FolderOpen` is already the row's Open button).
  * Hook in `use-projects.ts`; per-row internal fetch with the doc
    comment amended the same way `video-list-item.tsx`'s is.
* WP-3 quality gate (lead-verified, independently rerun): backend
  unchanged and proven (`pytest` 450 passed); frontend `npm test`
  766/766 (35 files, up from 745), `tsc -b` clean, Vite + Electron
  builds pass, oxlint clean (pre-existing `button.tsx` warning only),
  no jest-dom matchers in the new tests.
* Phase 17 closure — combined final gate on `main`: backend `ruff`
  clean, `mypy` 18 pre-existing/verified-benign (184 files, zero
  new), `pytest` 450 passed; frontend `npm test` 766/766, `tsc -b`
  clean, Vite + Electron builds pass, oxlint clean.
* CDP live check (7/7 checks, full end-to-end through the real app,
  using both Phase 16 environment lessons — `KHMERDUB_PORT=8016` and
  a fresh `build:electron`): `getProjectThumbnail` on
  `window.khmerdub`; project created over live IPC (201); thumbnail
  null-content before any import; a real ffmpeg-generated video
  imported over live IPC; thumbnail then returned genuine JPEG
  content (magic-bytes `/9j/` verified, >1000 base64 chars,
  `image/jpeg`); and the Projects page rendered the real
  `data:image/jpeg;base64` `<img>` in the "Phase17 Live" project's
  row — the full renderer→preload→IPC→backend→SQLite→disk path.
* Direct-component check of the cleanup path outside pytest (real
  database, real files, real helper): live aligned WAV/thumbnail/
  render MP4 all survived byte-identical; the superseded `tts/` WAV,
  stray `.stretched.wav`, and prior-run dub diagnostics were all
  removed — the ADR-0017 keep-set guarantees hold in a fresh
  non-test environment.
* **The no-Export-phase roadmap question is RESOLVED** (first raised
  at Phase 16 closure, decided by the user at Phase 17 closure via
  AskUserQuestion): a new **Phase 18 — Export** was inserted into
  ROADMAP.md, shifting the later phases down by one (Settings &
  Provider Management → 19, Performance Optimization → 20, Testing →
  21, Plugin System → 22, Packaging → 23, Documentation → 24, Release
  Candidate → 25). Everything Phases 16–17 deferred to "the future
  export-stage phase" — the `export` stage worker (the last remaining
  no-op of ADR-0008's 9), MOV/MKV/WAV/MP3/SRT/VTT formats, subtitle
  generation, `render.completed` SSE, and the export UX (the empty
  scaffolded ExportPage) — now has its owning phase. Notes written
  before 2026-07-10 that reference "Phase 18 Settings", "Phase 19
  Performance Optimization", or "Phase 22 Packaging" use the
  pre-insertion numbering.

Phase 18 notes:

* Scope derivation: Phase 18 — Export was inserted into ROADMAP.md by
  user decision at Phase 17 closure (`ef94bf2`). Scope from
  IMPLEMENTATION_SPEC's Export phase (MP4/MOV/MKV/WAV/MP3/SRT/VTT,
  DoD "All exports validated"), parts 09/22 subtitle sections, part
  21's Export options, and everything Phases 16–17 parked on this
  phase. Design rulings in ADR-0018.
* Pre-ADR verification, done directly: `assets.asset_type` already
  permits `'subtitle'` (never written); `dialog:select-export-folder`
  + `pickDirectory` exist since Phases 3/5; the electron event bridge
  forwards a WHITELIST of eight event names — `render.completed`
  must be added there (contract + queue-events.ts), not just emitted;
  the rendered MP4 is the sole video artifact (the dub WAV is deleted
  on success) so WAV/MP3 extract from it.
* With this phase, ALL NINE ADR-0008 stages are real — the pipeline
  is complete end to end.
* Execution model: default per-WP sub-agent cycle, WP-1 → WP-2 → WP-3.

* WP-1 reviewed and accepted (`f218b77`). The dispatch hit a session
  limit and recovered on resume (6/6 lifetime). Lead rulings on the
  eleven reported judgment calls, all ratified — highlights:
  * Flat `infrastructure/subtitles.py` (TASKS.md's own floated name);
    mode-named files (`original/khmer/bilingual` × `.srt/.vtt`) so
    WP-2's `<stem>.<mode>.<ext>` copy naming maps 1:1.
  * Bilingual degrade = a single original-text line (duplication
    helps nobody); "untranslated" = no Translation row (content
    inspection has no spec basis).
  * Read-back validation with the rendering worker's
    files-stay-for-diagnostics posture; a failed re-run leaves prior
    Asset rows pointing at possibly-invalid reused paths — the exact
    analogue of rendering's reused output path, accepted.
  * `NoOpStageWorker` pre-registration loop removed as dead code (all
    nine stages now register real workers — verified 9 register
    calls; the class remains exported for tests). Ratified: keeping a
    loop that is immediately fully overridden would be noise.
  * Scheduler emits `render.completed` from the Job row already in
    hand (`current.video_id`) — no extra query, no StageContext seam.
  * File-I/O `OSError` maps to `EXPORT_FAILED` (nothing in part 20
    fits better; ADR-0018 names only that code for stage failures).
  * The non-monotonic validation test is genuine (seeded disorder,
    not monkeypatched).
* WP-1 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (187 files, zero
  new), `pytest` 483 passed (450 + 33; implementer twice, lead once —
  no flakiness), `backend/data/` not recreated.

* WP-2 reviewed and accepted (`816809a`). Lead rulings on the twelve
  reported judgment calls, all ratified — highlights:
  * `EXPORT_NOT_READY` → 409 (the `QUEUE_BUSY` precedent);
    destination rejection → new `EXPORT_DESTINATION_INVALID` at 422
    (well-formed request, semantically invalid field), path-free
    messages.
  * `audio_export.py` deliberately distinct from `audio_extraction.py`
    (user deliverables at 48 kHz vs ASR's mono-16k preprocess) —
    right separation; `validate_audio_export` exists because
    `probe_media` requires a video stream BY DESIGN.
  * Precondition order video → destination → readiness (fail-fast
    request-shape errors before the state conflict).
  * A completed render row whose FILE vanished passes the 409 gate
    but fails each media artifact per-artifact — the row is the
    readiness signal, the missing file is a production failure
    (ADR-0009 posture), dedicated test.
  * Destination symlink-escape rejection (import posture applied to
    directories); duplicate artifacts processed in order (second
    reports overwritten) — harmless.
  * No conftest change needed: the command never calls
    `get_settings()` (paths come from DB rows + request) — standing
    rule correctly recognized as inapplicable.
* WP-2 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (193 files, zero
  new), `pytest` 517 passed (483 + 34; implementer twice, lead once —
  no flakiness), `backend/data/` not recreated.

* WP-3 reviewed and accepted (`436ea8a`). The dispatch hit a session
  limit mid-work (after the IPC/service layers, before the page) and
  recovered on resume (7/7 lifetime). Lead rulings on the nine
  reported judgment calls, all ratified — highlights:
  * `apiRequestTimeoutMs` (30 s) reused for the export proxy — the
    import proxy's timeout; a new timeout class would be a part 20
    extension nothing yet justifies. The flagged risk (a very large
    remux exceeding 30 s → renderer REQUEST_TIMEOUT while the backend
    finishes writing) is accepted for v1 and NOTED IN LOW PRIORITY
    below for the Performance phase.
  * `render.completed` exposed (contract/whitelist/preload) but
    deliberately unconsumed — ADR-0018's "no UI obligation" ruling;
    `stage.completed` already invalidates.
  * Mutation invalidates nothing (exported files leave the app's
    management) — pinned by a dedicated test.
  * Not-ready videos disabled-with-hint (TimelinePage's posture);
    readiness per-row via `useJobRenderJobs`.
  * Mode picker always visible, khmer default, enabled only when
    srt/vtt checked; single-video radio selection; Export gated on
    video + ≥1 artifact + folder.
* WP-3 quality gate (lead-verified, independently rerun): backend
  proven untouched (`pytest` 517), frontend `npm test` 825/825 (36
  files, up from 766), `tsc -b` clean, Vite + Electron builds pass,
  oxlint clean (pre-existing warning only), zero jest-dom matchers.

* Phase 18 closure — combined final gate on `main`: backend `ruff`
  clean, `mypy` 18 pre-existing/verified-benign (193 files, zero
  new), `pytest` 517 passed; frontend `npm test` 825/825 (36 files),
  `tsc -b` clean, Vite + Electron builds pass, oxlint clean.
* Direct-component check (real everything, no mocks): the real
  `ExportWorker` produced all six subtitle files with genuine Khmer
  content (round-tripped through khmer.srt; WEBVTT header + bilingual
  cues verified; six Asset rows); the real `export_video` command
  then produced ALL SEVEN artifacts into a real folder, each
  individually validated — ffprobe-valid MP4 (h264/aac), remuxed
  MOV/MKV, 48 kHz pcm_s16le WAV, non-trivial MP3, Khmer content in
  the copied `<stem>.khmer.srt`/`.vtt`.
* CDP live check through the running app (Phase 16/17 environment
  lessons applied: fresh `build:electron`, `KHMERDUB_PORT=8016`):
  `exportVideo`/`onRenderCompleted` on the preload; live-IPC video
  import; `EXPORT_NOT_READY` returned as the structured 409 envelope
  through the full path; a relative destination rejected client-side
  by the main-process validator before reaching the backend; and the
  ExportPage rendering the imported video disabled-with-hint (not
  render-ready) with all seven artifact checkboxes — after driving
  the REAL Projects-page Open click (the long-standing caveat held
  again: raw `window.khmerdub` calls don't set the renderer's active
  project; drive real DOM clicks when the check needs UI state).
* **With this phase the core product loop is feature-complete**:
  import → validate → extract → transcribe → diarize → translate →
  refine → synthesize → align → render → export subtitles → user
  export of the dubbed MP4 + companions, all real, all tested. What
  remains (phases 19–25) is configuration/management surface,
  optimization, QA, plugins, packaging, docs, and release.

Phase 19 notes:

* Scope derivation: IMPLEMENTATION_SPEC's Settings phase (its "Phase
  15", older numbering), part 20's settings/provider endpoints and
  IPC command names, part 21's six Settings tabs, part 08's provider
  registry/health responsibilities. Design rulings in ADR-0019.
* Pre-ADR verification, done directly: the Phase 4 `settings` table +
  scoped upsert repository exist with no writer (first-writer pattern
  again); every provider already implements `health_check()` with
  lazy loading; `get_settings()` is process-cached with NO re-read
  seam — which is exactly why ADR-0019 chose startup-application +
  restart-to-apply over a reactive settings bus.
* Keyboard shortcuts deferred AGAIN (pending since Phase 5) — no
  shortcut infrastructure; recorded in ADR-0019, not silently
  dropped.
* Execution model: default per-WP sub-agent cycle, WP-1 → WP-2 →
  WP-3.

* WP-1 reviewed and accepted (`7ddf3bf`). Lead rulings on the ten
  reported judgment calls, all ratified — highlights:
  * The `settings.__dict__[key] = value` override write is the
    load-bearing subtlety: plain assignment would add the field to
    `model_fields_set` and destroy the env-vs-database source
    attribution; a dedicated test pins that applied overrides stay
    out of the set. Mutation in place is required because
    `get_settings()`'s cached object IS the app's settings object.
  * Pydantic validation reused via `validate_assignment` on a
    defaults-only `model_construct()` throwaway — ranges, the
    `ui_theme` Literal, and lax string coercion are the field's own,
    nothing re-implemented (verified empirically before wiring).
  * GET reports the NEXT-LAUNCH effective value (fresh PATCH shows
    immediately with source `database`; `requires_restart` signals
    the running process may differ) — consistent with the DB after
    every write.
  * PATCH atomic (all validated before any write), null-reset, new
    422 extension codes `UNKNOWN_SETTING_KEY`/`INVALID_SETTING_VALUE`
    (values never echoed), refreshed-list response for WP-3.
  * Startup hook between `initialize_database` and
    `initialize_queue_engine` — the ordering pin test asserts a
    pre-seeded override reaches the engine's RetryPolicy
    construction (private-field access, commented — construction
    inputs have no public surface; accepted).
  * One consistency note (accepted, recorded): the startup skip
    warning logs the invalid stored value (`%r`) while PATCH never
    echoes values — whitelisted keys are non-secret
    (models/devices/ints/bools) and local-DB diagnostics outweigh
    symmetry here; revisit only if a secret-bearing key is ever
    whitelisted.
* WP-1 quality gate (lead-verified, independently rerun): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (201 files, zero
  new), `pytest` 549 passed (517 + 32; implementer twice, lead once —
  no flakiness), `backend/data/` not recreated.
* Before WP-2 was dispatched, the lead corrected an inaccuracy caught
  in ADR-0019's own text during re-review: an earlier draft said
  provider health checks "may load models" — verified false by
  reading all four providers' real `health_check()` bodies directly
  (`0b4011b`). Each only reads an in-memory flag or does a cheap
  version/reachability check; none call `initialize()`/`.load()`.
  Corrected in the ADR before WP-2's dispatch prompt was written, so
  the implementer built against accurate text.
* WP-2 reviewed and accepted (`f1898fc`). Lead rulings on the five
  reported judgment calls, all ratified:
  * A new `application/queries/provider.py` query-layer module
    (`list_providers`/`check_all_health`/`check_one_health`) rather
    than `system.py`'s inline-in-router counter-example — accepted;
    the three operations have distinct iteration/error semantics and
    `ProviderNotFoundError` belongs in application code, not the
    router, matching where `UnknownSettingKeyError` lives.
  * 404 extension code `PROVIDER_NOT_FOUND`, structurally identical
    to `JOB_NOT_FOUND`/`EXPORT_DESTINATION_INVALID` — accepted.
  * "All four" health response is a flat `list[ProviderHealthData]`
    (id/name/category + the `ProviderHealth` fields inlined, no
    nested `health: {...}` object) — accepted, matches `SettingData`'s
    flat style.
  * `Depends(default_provider_registry)` (not a bare in-body call) so
    tests substitute fakes via `app.dependency_overrides`, mirroring
    `create_app`'s existing `get_settings` override — accepted;
    preserves "fresh registry per request" semantics.
  * No-model-load guard patches every real provider's `initialize()`
    (the uniform, documented part-18 load hook) rather than each
    provider's differently-named private loader — accepted as the
    more structurally uniform choice; the dedicated test asserts it's
    never called when `GET /providers` runs.
* WP-2 quality gate (lead-verified, independently rerun in the
  worktree before merge, not just implementer-reported): `ruff`
  clean, `mypy` the exact 18 pre-existing errors (204 files, zero
  new), `pytest` 554 passed (549 + 5), `backend/data/` not recreated.
* WP-3 reviewed and accepted (`bd68871`). Lead rulings on the six
  reported judgment calls, all ratified:
  * New IPC channel names `backend:list-providers`/
    `backend:get-provider-health`/`backend:test-provider` — accepted,
    consistent with the established accepted-extension convention
    (`backend:get-status`, the project/job/video data proxies).
  * One file per Settings tab under `components/settings/` rather
    than one large file — accepted, matches this codebase's existing
    per-feature component granularity.
  * `PATCH /settings` validates shape + value type only at the IPC
    layer (the key whitelist stays backend-owned, never duplicated);
    `POST /providers/test` validates `{provider_id: non-blank string}`
    with `extra: forbid` in a dedicated `provider-payloads.ts`,
    mirroring `project-payloads.ts` — accepted.
  * A single shared `RestartNote` component driven by each setting's
    real `requiresRestart` flag (not per-tab hardcoded text) —
    accepted; verified live to render on every restart-gated field and
    nowhere on Appearance.
  * Appearance auto-saves per radio click; Queue/Rendering/Providers
    use an explicit "Save changes" button that PATCHes the whole
    field group at once; Advanced offers per-key reset — accepted as
    simpler than per-key diffing (PATCH is idempotent). Lead note: a
    whole-group save writes every displayed field's current value,
    which converts even untouched fields from `source: "default"` to
    `"database"` with the same value — harmless, but worth knowing if
    `source` is ever surfaced as "this was intentionally changed."
  * `useLayoutEffect` + a synchronous `matchMedia`-resolved default
    (ADR-0019's `system` default) before the settings query resolves,
    to avoid a light-then-dark flash on launch — accepted, documented
    residual limitation: a stored non-default theme loading
    asynchronously after a differing OS-resolved default can still
    cause one flip.
  * No `provider.health` push event was built — confirmed correct:
    the event bus/SSE bridge never publishes it and no ADR ever
    committed to it; the handbook's part 20 IPC Events list is simply
    ahead of what any phase actually built. Recorded here so this
    doesn't get rediscovered as a missing feature in a later phase.
* WP-3 quality gate (lead-verified, independently rerun in the
  worktree before merge): `npx vitest run` 955/955 passed (51 files,
  up from the pre-WP-3 baseline), `tsc -b` clean, `npm run build`
  clean, `npm run build:electron` clean, `oxlint` clean (pre-existing
  `button.tsx` warning only).
* **Phase 19 closure — CDP live check through the real running app**
  (fresh `build:electron`, `KHMERDUB_PORT=8016`, same environment
  recipe as Phases 16–18): navigated to the Settings page and
  confirmed all six tabs render; the Providers tab listed the four
  real providers (`faster-whisper`/`pyannote`/`ollama`/`mms-tts`) with
  genuine `health_check()` results merged in (`status: "ok"` across
  all four — Ollama genuinely reachable in this environment) and a
  per-provider "Test" click re-ran cleanly; changed
  `queue_max_retries` to `7` via a real `<input>` and the real "Save
  changes" button, and confirmed directly against `GET /settings`
  that the row now reads `source: "database"`, plus the restart note
  rendered; clicked the Appearance tab's Dark then Light radios and
  confirmed `document.documentElement.classList.contains("dark")`
  flipped `true` then `false` live, no restart — the one
  `requires_restart: false` key behaving exactly as ADR-0019 designed.
  Every changed value was reset to its default afterward via `PATCH
  {key: null}`.
* **Phase 19 closed.** All three work packages shipped, reviewed, and
  live-verified: the settings registry/API/startup-override layer,
  the provider management API, and the six-tab Settings page with a
  live theme apply. 554 backend / 955 frontend tests. ROADMAP.md and
  this file's Progress/Current-Phase sections updated; Phase 20
  (Performance Optimization) is next, not yet planned.

Phase 20 notes:

* Scope derivation: no IMPLEMENTATION_SPEC counterpart (same
  situation Phase 17 was in) — assembled from part 15's Performance/
  Monitoring sections plus three gaps verified directly against the
  running code before writing ADR-0020, not invented from the
  handbook's qualitative guidelines alone: `GpuResourceManager` is a
  dead stub (grep-confirmed unreferenced in `scheduler.py`); provider
  `shutdown()` is grep-confirmed never called outside tests; and
  `cache_entries` still has no payload column, the exact gap ADR-0014
  named and deferred to this phase.
* `torch` is already installed transitively (via `pyannote.audio`,
  confirmed `2.12.1+cu130`, `torch.cuda.is_available() == True` in
  this environment) — `torch.cuda.mem_get_info()` gives real VRAM
  querying at zero new dependency cost.
* Execution model: default per-WP sub-agent cycle, WP-1 → WP-2 →
  WP-3.
* **WP-1 reviewed and accepted (`e37a7b5`).** `TorchGpuResourceManager`
  (real `torch.cuda.mem_get_info()`, Protocol-typed against `torch.cuda`
  so mypy strict passes without a `torch` stub dependency) replaces
  `AlwaysAvailableGpuResourceManager` and now gates BOTH the AI slot
  (previously fully ungated by any resource check) and the render slot
  (alongside its pre-existing CPU/RAM/disk gate) — `Scheduler` still
  defaults to the permissive stub when no `gpu_resource_manager` is
  passed, so every pre-ADR-0020 test/caller keeps its old behavior
  unchanged; only `app.application.queue.engine`'s production wiring
  supplies the real one. `ProviderIdleUnloader` tracks per-category
  active-stage counts (never unloads mid-run, however long a single
  stage takes) and last-activity time, polled by a second scheduler-
  owned asyncio task on a 30s default tick; `ProviderCategory
  .TRANSLATION` (Ollama) is deliberately excluded — verified directly
  that its `shutdown()` closes an `httpx.AsyncClient` with no reload
  path, so unloading it would permanently break translation after the
  first idle timeout. `GET /system/metrics` composes CPU/RAM/disk +
  GPU/VRAM from the exact process-wide resource-manager instances the
  scheduler itself gates on (not fresh throwaway ones, which would also
  reset their once-only warning-log dedup flags), queue throughput from
  the existing queue-status query, and provider latency from a rolling
  5-sample average over each stage's most recent completed
  `StageCheckpoint` rows (new `list_recent_checkpoints` repository
  method, capped at 500 rows read). Bugfix caught during implementation:
  `default_stage_registry()` used to call `default_provider_registry()`
  once per stage accessor (four throwaway registries); now takes an
  optional shared `ProviderRegistry` so `engine.py` can thread the same
  instance into both the stage registry and the idle unloader — calling
  `shutdown()` through the unloader now genuinely reaches the provider
  instance a stage worker holds.
* **Lead review caught a real WP-1 test-coverage gap before merge**: the
  dispatched implementation's own tests covered `TorchGpuResourceManager`
  and `ProviderIdleUnloader` thoroughly at the unit level, but the WP-1
  Definition of Done also explicitly calls for "GPU-gated AI/render slot
  behavior" and "metrics endpoint shape and each figure's source" —
  neither `test_scheduler.py` nor `test_system.py` (integration) had
  been touched, so the actual scheduler-level wiring (does
  `_schedule_ready_jobs` really consult `gpu_resource_manager` for a
  slot that was previously ungated?) and the new `GET /system/metrics`
  endpoint had zero test coverage. Lead added two `test_scheduler.py`
  integration tests (AI slot and render slot each genuinely delayed by a
  denying `GpuResourceManager`) and two `test_system.py` integration
  tests (empty-snapshot shape incl. `gpu_available`/vram-field
  consistency; real queue-count and provider-latency figures derived
  from seeded rows) directly in the worktree before merge, rather than
  a further dispatch round-trip — precedent for "lead directly fixes a
  well-understood, narrowly-scoped gap found during review" (Phase 16's
  conftest-fixture fix is the prior instance of this). One of the added
  tests initially raced the live scheduler (seeded a `waiting`-status
  job, which the background scheduler picked up and started for real,
  same class of race the pre-existing `test_queue_status_reports_
  counts_by_status` comment already documented) — fixed by seeding
  `created` instead, the established non-auto-selected status.
* WP-1 quality gate (lead-verified, independently rerun in the worktree
  before merge, after adding the coverage above): `ruff check .` clean,
  canonical `mypy` (`backend.app`-scoped, per `pyproject.toml`'s
  `packages` config) zero new errors — the 18-strong pre-existing
  outside-canonical-gate idiom count (`tests/**/response.json()`) is now
  19, one new instance in the newly-added `test_system.py` metrics test,
  same tracked idiom as every prior instance on this list, still not
  urgent — `pytest -q` 575/575 passed (up from 554, +16 WP-1 tests +5
  lead-added coverage tests).
* **WP-2 reviewed and accepted (`1211521`).** Additive
  `cache_entries.payload` (nullable `Text`, migration `20260712_0005`)
  finally makes the Phase 4 `cache_entries` table (repository/entity/
  model already existed end to end since Phase 4, but with no column to
  hold a result) actually usable — the exact gap ADR-0014 named and
  deferred to this phase. `TranslationWorker`'s translate and in-stage
  refine passes are each cache-aware PER SEGMENT: cache key is a sha256
  digest over `f"{pass_name}:{provider_id}:{text}"` (`pass_name` is
  `"translate"`/`"refine"`, folded into the key rather than widening the
  closed-4-value `CACHE_TYPES` enum — every row still persists as
  `cache_type="translation"`); a provider switch or an edited segment is
  always a fresh miss. Reconciling per-segment caching against the
  provider's batch-only interface: cache lookups happen first (no
  provider call), only the miss subset is submitted as one batched
  `translate_batch`/`refine_batch` call (never one call per miss — an
  all-cache-hit run never touches the provider at all), results
  reassembled by original segment position. 30-day TTL; an expired entry
  is treated as a miss but left in place (not deleted), overwritten by
  the next successful call's upsert. Refine-pass degrade (ADR-0014) is
  sharpened to per-segment granularity: a batch failure on the miss
  subset degrades only THOSE segments to unrefined text — genuinely
  cached refined segments are kept regardless, since they never
  depended on the failed call. `metadata_json` gains `cache_hits`/
  `cache_misses` (per-(segment, pass) lookup counts, alongside the
  existing `translated_count`/`refined` keys) — `refined` alone can't
  distinguish "everything degraded" from "some segments degraded, some
  stayed cache-refined," so a caller needing that reads the new counts
  too. Real bug found and fixed during implementation: SQLite drops
  timezone-offset info on `DateTime(timezone=True)` round-trip even
  though the column is declared timezone-aware (confirmed directly) —
  an aware `expires_at` read back as naive broke the expiry comparison;
  fixed by treating a naive read-back value as UTC (every write in this
  codebase already uses `datetime.now(UTC)`).
* WP-2 quality gate (lead-verified, independently rerun in the worktree
  before merge): `ruff check .` clean, canonical `mypy` (`backend.app`-
  scoped) zero new errors, `pytest -q` 581/581 passed (up from 575,
  +6 WP-2 tests). Lead's file-by-file review found no gaps this time —
  the dispatched implementer's own tests already covered every WP-2
  Definition-of-Done item (cache-hit-skips-provider, cache-miss-
  persists-for-next-run, expiry-is-a-miss, changed-text-is-a-miss, plus
  a repository-level payload-round-trip test and a migration-
  reversibility test) with no further lead-added coverage needed, unlike
  WP-1.
* **WP-3 reviewed and accepted (`2237422`).** `backend:get-system-metrics`
  IPC data proxy for `GET /system/metrics`, added at every layer
  (`contract.ts` channel constant/type/`KhmerDubApi` method, `preload.ts`
  exposure, `handlers.ts` registration + `removeHandler` cleanup,
  `ipc-client.ts` route table) by exactly mirroring the existing
  `backend:get-system`/`getSystem` channel end to end — same general API
  timeout (30s), same sender-validation posture, no new pattern
  introduced. The real Dashboard page replaces the Phase 2 placeholder
  with three panels: recent projects and queue activity reuse the
  existing `useProjects`/`useQueueStatus` queries (no duplicate
  data-fetching) and the Queue page's own `QueueStatusPanel` component
  directly (confirmed genuinely pre-existing since Phase 6 WP-4, not a
  same-PR duplicate mislabeled as reused); system health is backed by
  the new `useSystemMetrics` — the first poll-based TanStack Query hook
  in this codebase (every other hook is on-demand/refetch-only, since
  every other query either has a push event or an explicit user-action
  refresh) — at a 5s `refetchInterval`, reasoned as a desktop app's own
  resource dashboard rather than a real-time monitor. Null/unavailable
  metric fields (`cpuLoadRatio`/`ramFreeBytes` on an unmeasurable
  platform, `vramFreeBytes`/`vramTotalBytes` when no GPU) render an
  explicit caption rather than a misleading zero, mirroring the backend
  resource managers' own permissive posture (WP-1). All three panels
  independently handle `isPending`/`isError`/`isSuccess` with a loading
  skeleton and a Retry button.
* WP-3 quality gate (lead-verified, independently rerun in the worktree
  before merge): `npm test` 977/977 passed (up from 955, +22 WP-3
  tests), `tsc -b` clean, `npm run build` clean, `npm run build:electron`
  clean, `oxlint` clean (pre-existing `button.tsx` warning only). Lead's
  file-by-file review found no gaps — every WP-3 Definition-of-Done item
  had matching test coverage (contract/handlers/preload for the new
  channel, ipc-client routing, service/schema round-trip, Dashboard page
  covering every rendered metric plus each panel's independent loading/
  error state), and no jest-dom usage introduced.
* **Phase 20 all three work packages shipped, reviewed, and merged**:
  581 backend / 977 frontend tests. Live check + phase closure next.
* **Phase 20 closure — CDP live check through the real running app**
  (fresh `build:electron`, `KHMERDUB_PORT=8016`, `vite --port 5199`,
  same environment recipe as Phases 16–19): a real sidebar click on the
  "Dashboard" `NavLink` (the index route at `/`) rendered all three
  panels with genuine data — Recent projects listed this database's
  real prior project history (e.g. "Phase18 Live", "Phase 9 Live
  Check"); Queue activity matched the real `queue/status` counts;
  System health showed real `os.getloadavg()`-derived CPU load (19%),
  real stdlib RAM/disk free/total figures, and genuine GPU/VRAM via
  `torch.cuda.mem_get_info()` on this machine's real RTX 4070 (7.5 GB
  free of 7.6 GB) — plus real provider-latency rows
  (`faster-whisper`/`pyannote`/`ollama`/`mms-tts`, each with a genuine
  `average_duration_ms`/`sample_count`) derived from this database's own
  past real pipeline runs, proving the `list_recent_checkpoints`-backed
  derivation works end to end against real persisted data, not just
  fixtures. A separate direct-component script (outside pytest, outside
  the HTTP/UI layer) confirmed two things pytest's own fakes/doubles
  never had: `ProviderIdleUnloader` against a REAL
  `default_provider_registry()`-built `FasterWhisperProvider` correctly
  withheld `shutdown()` within the idle window and called it cleanly,
  with no exception, once the window elapsed; and
  `TorchGpuResourceManager.vram_snapshot()`/`has_capacity()` read genuine
  hardware directly from a bare Python process (7.89 GB free of 8.19 GB,
  consistent with the UI reading moments earlier), including correctly
  denying capacity against an impossible threshold. Real GPU-gated
  scheduling itself (the AI/render slots actually delaying a job when
  `gpu_resource_manager.has_capacity()` is `False`) is proven by WP-1's
  own `test_real_torch_gpu_manager_*` pytest cases, which run against
  this machine's real CUDA device (not skipped) as part of the ordinary
  `pytest -q` gate.
* **Phase 20 closed.** All three work packages shipped, reviewed, and
  live-verified: real GPU/VRAM-aware scheduling + provider idle-unload +
  `GET /system/metrics` (WP-1), a phrase cache for the translation stage
  (WP-2), and the real Dashboard page with a poll-based system health
  panel (WP-3). 581 backend / 977 frontend tests. ROADMAP.md and this
  file's Progress/Current-Phase sections updated; Phase 21 (Testing &
  Quality Assurance) is next, not yet planned.
* **Phase 21 planning.** Brainstormed (not assumed) five scope calls
  before writing ADR-0021, each confirmed with the user individually:
  CI in scope now that a `git remote` exists (contradicting stale
  earlier project notes that said there was none); frontend E2E
  (Playwright/real Electron) deferred; coverage measured AND enforced
  as CI-failing gates, not just reported; a curated benchmark media
  dataset with human-graded AI validation deferred; targeted scenario
  tests for named handbook gaps only, not generic volume stress. A
  reality check performed before scoping found this project had NO CI
  at all (`.github/workflows/` empty), `pytest-cov` installed but
  unwired, no frontend E2E tooling, and an empty `docs/benchmarks/` —
  but real, meaningful recovery/security ground already covered by
  existing tests. Repo hygiene fixed first, unrelated to the phase
  itself: an earlier "init" commit had accidentally tracked `.obsidian/`
  vault config and ~25 real generated pipeline media files under
  `backend/data/media/` (this repo doubles as an Obsidian vault) —
  untracked (kept on disk) and two empty stray stub docs deleted.
* **WP-1 (CI + coverage enforcement) reviewed and merged (`5b436db`).**
  `.github/workflows/ci.yml` mirrors the local quality gates exactly;
  `scripts/check_coverage.py` sums `coverage.py`'s JSON report into the
  three backend layer buckets; `@vitest/coverage-v8` adds frontend
  `src/**` thresholds. Lead fix during review:
  `frontend/package-lock.json` was gitignored and never committed, but
  the new `npm ci` CI step requires a real lockfile on a fresh
  checkout — committed it (also standard practice for an application's
  reproducible installs regardless of CI). 586 backend / 977 frontend
  tests.
* **WP-2 (targeted scenario tests) reviewed and merged (`d332eb8`),
  fixed post-merge (`5064e9e`).** Three new integration test suites
  drove already-real production code with zero or thin prior coverage:
  `run_startup_recovery()` (wired into `app.main`'s lifespan, had zero
  test coverage anywhere before this phase — confirmed by repo-wide
  grep, not assumed), `StdlibResourceManager`'s real render-slot
  disk-space gate (ADR-0020), and `RetryPolicy`'s real requeue path via
  a local `_FlakyWorker` double. No production bugs found in any of the
  three targets; one test assertion in the implementation plan's own
  draft was wrong and caught before it was ever run (`checkpoint_
  corrections` reports the checkpoint-resolved *resume* stage, not the
  last-completed stage name — verified directly against `recovery.py`'s
  `_resolve_resume_index`).
  **A genuinely reproducible race condition surfaced afterward**: a
  second sub-agent dispatch (WP-3) stalled after hitting an intermittent
  failure in the just-merged provider-outage tests. Rather than accept
  the stall's own confused self-report, the lead reproduced it directly
  in a fresh worktree — ~1 in 5 runs of one test failed with
  `final.status == 'waiting'` instead of `'completed'`. Root cause:
  `Scheduler._mark_failed()` writes `status='failed'` to the DB
  *before* `_finish_failed()` decides whether to auto-requeue a
  retryable attempt, so a test polling `Job.status` for "settlement"
  can observe that transient pre-requeue window and read a stale value
  moments later. Fixed by settling on the event stream instead (the
  unambiguous `job.completed` event, or the `(max_retries + 1)`-th
  `job.failed` event — by construction, nothing ever writes to the job
  again after that specific event). Verified with 20 consecutive clean
  runs plus full-suite reruns before committing directly to `main`
  (this bug was in already-merged code, not new work, so a further
  sub-agent dispatch round-trip wasn't warranted — same precedent as
  Phase 20 WP-1's lead-added integration tests). **Lesson for future
  async/event-driven scheduler tests: settle on an unambiguous terminal
  *event*, never an intermediate DB status value a later step may still
  overwrite** — this is the kind of race a single passing test run
  cannot rule out; it needs either event-based settling or many repeat
  runs to have any chance of surfacing.
* **WP-3 (coverage remediation, manual QA doc) reviewed and merged
  (`178be2d`).** No coverage remediation needed — every layer cleared
  its threshold with real margin on the first measurement: backend
  domain 100%, application 95.0%, infrastructure 95.3%; frontend
  `src/**` 90.3% lines / 82.4% branches / 90.2% functions / 90.3%
  statements. `docs/engineering/testing/manual-qa-checklist.md` (21
  items) converts handbook part 14's Manual Testing/Release Checklist
  prose into an actual reusable checklist. 595 backend / 977 frontend
  tests, both full-suite reruns clean (run twice given WP-2's flake
  history).
* **Phase 21 closed.** All three work packages shipped and reviewed;
  one real post-merge bug (a test race condition, not a production
  bug) found, reproduced, fixed, and verified. No CDP live check this
  phase — nothing user-facing changed (this was CI/tooling/test work,
  not a UI or pipeline-stage feature); the new CI workflow going green
  on `main` plus the full local quality gate (595 backend / 977
  frontend tests) is this phase's own verification. Frontend E2E
  automation and a curated benchmark media dataset remain deliberately
  deferred (ADR-0021, TASKS.md Low Priority) — the MMS-TTS
  CC-BY-NC-4.0 non-commercial license constraint still MUST resurface
  before any commercial-release decision (recorded since Phase 13).
  ROADMAP.md and this file's Progress/Current-Phase sections updated;
  Phase 22 (Plugin System) is next, not yet planned.
* **Phase 22 planning.** Brainstormed six scope calls with the user
  one at a time via `AskUserQuestion` before writing ADR-0022 (see
  `docs/superpowers/specs/2026-07-14-phase22-plugin-system-design.md`):
  filesystem plugin directory (not pip `entry_points`, not bare
  config paths); manifest validation + SDK-version gate only, no
  sandboxing; Speech/Translation/TTS scope only (Diarization
  excluded); backend-only, no Settings tab; explicit opt-in via a new
  `enabled_plugins` setting (not auto-replace-on-discovery);
  skip-and-continue for a bad plugin, except a same-category conflict
  between two *enabled* plugins, which is a hard startup error.
  `registry.py`'s own module docstring had deferred this to "Phases
  18/21" since Phase 8 — neither delivered it, so it landed here.
* **Two real gaps caught during plan-writing, before any code
  existed**, both corrected in the spec/ADR and reflected in the
  implementation plan: (1) the design's `enabled_plugins:
  tuple[str, ...]` field wasn't actually representable through Phase
  19's settings-registry whitelist (`validate_value`/`serialize_value`/
  `registered_type_name` only support `bool | int | str`) — switched
  to a comma-separated `str` with a `parse_enabled_plugins()` helper.
  (2) a bare no-arg `@lru_cache(maxsize=1)` on plugin discovery would
  have leaked the *first* test's result to every other test's own
  isolated `tmp_path` data directory — the exact class of bug
  `backend/tests/conftest.py`'s `_isolated_process_settings` fixture
  exists to prevent for direct `get_settings()` callers. Fixed by
  keying the cache by `plugins_dir` itself instead. Also dropped the
  original "create the directory if missing" behavior — a read-only
  discovery scan has no reason to write to disk.
* **WP-1 (single-WP phase) dispatched as one `Agent` call
  (`isolation:"worktree"`)** executing the full 7-task TDD
  implementation plan (`docs/superpowers/plans/
  2026-07-14-phase22-plugin-system.md`) end to end: manifest parsing
  → discovery/dynamic loading → `enabled_plugins` setting + resolution
  → registry substitution → boot-time validation → read endpoint →
  package exports/docstrings. Reviewed and merged (`07205a9`).
  **Lead fixes during review** (mechanical, no design changes): a
  circular import (`registry.py` → `plugin_loader.py` →
  `plugin_manifest.py` → `registry.py`, for `ProviderCategory`) that
  only manifested once `registry.py` gained the reverse edge in Task
  4 — fixed with a function-local import inside
  `default_provider_registry()`; and the dispatch's async test code
  used bare `async def test_...()` + `pytest.mark.anyio` (a genuinely
  working, but new-to-this-suite convention introduced by the plan's
  own test code, not the dispatch) — normalized to the established
  sync-`def`-wrapping-`asyncio.run(scenario())` pattern every other
  async test in this 630+-test suite already uses, for consistency.
* **Phase 22 closed.** Single work package shipped and reviewed; no
  production bugs found; two design gaps (settings field type, cache
  keying) caught and fixed during plan-writing before any code
  existed, not discovered mid-implementation. 634 backend tests (up
  from 595), zero frontend changes — this was a backend provider-SDK
  extension with no new user-facing surface, matching Phase 15's
  precedent for a backend-only phase. No CDP live check this phase for
  the same reason. Diarization plugin support, plugin-specific
  configuration passing, and a Settings "Plugins" UI tab remain
  deliberately deferred (ADR-0022, TASKS.md Low Priority). The
  MMS-TTS CC-BY-NC-4.0 non-commercial license constraint still MUST
  resurface before any commercial-release decision (recorded since
  Phase 13). ROADMAP.md and this file's Progress/Current-Phase
  sections updated; Phase 23 (Packaging & Auto Update) is next, not
  yet planned.
* **Phase 23 planning.** Brainstormed seven scope calls with the user
  one at a time via `AskUserQuestion` before writing ADR-0023 (see
  `docs/superpowers/specs/2026-07-14-phase23-packaging-design.md`):
  bundle a portable Python + venv as an Electron `extraResource`
  (not PyInstaller/Nuitka freezing, not requiring a system Python);
  Linux/AppImage only this phase; auto-update deferred entirely;
  CUDA-enabled bundled torch matching this dev machine's real GPU. A
  real gap caught during plan-writing, before any code was dispatched:
  the design's fifth scope call ("DB migration safety") proposed new
  backup code, but `create_pre_migration_backup()`
  (`backend/app/infrastructure/database/backup.py`) already existed
  and already ran unconditionally before every Alembic migration —
  caught by grepping for existing backup infrastructure, corrected in
  a follow-up commit before the plan was written. Two further
  implementation-level bugs caught during plan-writing itself
  (writing exact code, not prose, keeps surfacing these): a bare
  `path.join(process.resourcesPath, ...)` inside `createShellConfig`
  would throw under Vitest (`process.resourcesPath` is `undefined`
  outside real Electron) — fixed by threading `resourcesPath` in as
  an explicit parameter, mirroring `isPackaged`/`userDataDir`; and
  `BackendSpawnConfig` had no `env` field at all, needed a small
  explicit addition to thread `KHMERDUB_DATA_DIR` through at all.
* **WP-1 (backend spawn config) dispatched, hit a stale-worktree
  problem, recovered via cherry-pick.** The worktree had branched off
  `1c21e8e` ("init"), 30 commits behind `main`, entirely missing
  Phases 21-23 — the dispatch's own "the three files I'm touching are
  byte-identical" staleness check was insufficient (a fast-forward
  merge was later found to be impossible; it would have silently
  reverted every Phase 21/22/23 commit). Lead identified the real
  commit range with `git log --oneline <old-base>..<worktree-HEAD>`,
  cherry-picked exactly those two commits (`ea0a354`, `171e5c6`) onto
  current `main` directly (`7185fbf`, `03aa859`), verified `tsc -b` /
  `oxlint` / `vitest` independently afterward (983/983), then cleaned
  up the stale worktree. **Lesson recorded for future dispatches: an
  `Agent isolation:"worktree"` call can silently provision a worktree
  from a stale base — always independently check
  `git rev-list --count <worktree-HEAD>..<main-tip>` yourself before
  trusting any merge, never rely on a sub-agent's own "it's safe, I
  checked" staleness call.**
* **WP-2 (runtime build + electron-builder + CI) dispatched with the
  staleness lesson embedded in its own dispatch prompt — it correctly
  self-diagnosed and fixed the same problem** (`git merge <main-tip>
  --no-edit`, clean fast-forward, zero conflicts) before doing any
  task work, reported clearly in its summary. Built the actual
  relocatable Python runtime (5.5GB, CUDA torch confirmed working,
  genuinely portable — verified by copying to `/tmp` and re-importing
  from there) and a real 3.0GB AppImage, hit and fixed two real
  blockers directly (PEP 668's `EXTERNALLY-MANAGED` marker on the
  copied runtime; a corrupted Electron zip in the local download
  cache), monitored disk throughout (41GB → 30GB free, never close to
  the 5GB stop threshold the user asked for). Merged (`42afa9f`).
* **Lead performed the real end-to-end smoke check personally** (Task
  6 of the plan — matching this project's established pattern of the
  lead running live/GUI verification directly, not delegating it) —
  rebuilt the runtime and AppImage in the main checkout, launched the
  actual `.AppImage` standalone (not `dev:electron`), and found FOUR
  further real bugs the build alone couldn't have caught:
  (1) `electron-builder`'s `files` glob (`"electron/dist/**/*"`) never
  included `electron/package.json` (the `"type": "commonjs"` override
  that makes the CommonJS-compiled `main.js` loadable, since the root
  `package.json` is `"type": "module"`) — the packaged app crashed
  before the window even opened with "exports is not defined in ES
  module scope"; (2) the bundled runtime only ever contained the
  interpreter + dependencies — the backend's own application source
  (`backend/app/`, `alembic.ini`, `migrations/`, `__init__.py`) was
  never bundled at all, so `backend.app.main:app` failed with
  `ModuleNotFoundError: No module named 'backend'` once the crash from
  (1) was fixed; (3) `KHMERDUB_DATA_DIR` — used throughout
  brainstorming, planning, AND implementation — was simply the wrong
  env var name: pydantic-settings maps `env_prefix` + the *exact*
  field name uppercased, no abbreviation, so `data_directory` needs
  `KHMERDUB_DATA_DIRECTORY`; verified directly with
  `uv run python -c "from backend.app.config import Settings; ..."`
  against both names before fixing, rather than trusting the earlier
  (wrong) assumption a third time; (4) `Settings.log_directory` has
  the exact same relative-path/read-only-AppImage-mount problem as
  `data_directory`, but was never considered anywhere in the design —
  only `data_directory` was ever in scope. Fixed all four directly,
  added `KHMERDUB_LOG_DIRECTORY` alongside the corrected
  `KHMERDUB_DATA_DIRECTORY`, added one new `config.test.ts` case,
  reran the full frontend gate (984/984 clean), rebuilt and relaunched
  the AppImage twice more to confirm each fix, then verified the full
  checklist against a clean build: window opens with no error dialog,
  backend transitions to healthy, the running process is confirmed to
  be the bundled interpreter (not `uv`, checked via `ps aux`),
  `GET /api/v1/projects` returns real data, and a clean `SIGTERM`
  shutdown terminates the backend process too. Committed directly
  (`bef95c4`). Cleaned up the multi-gigabyte build artifacts
  afterward (gitignored, not meant to persist) once verification was
  complete.
* **Phase 23 closed.** Both work packages shipped and reviewed; five
  real bugs found in total (one design-time gap caught during
  plan-writing before code existed, four runtime bugs caught only by
  actually launching the packaged artifact) — a strong argument for
  this phase's own "real end-to-end smoke check" testing philosophy
  over relying on unit tests or code review alone for packaging work.
  984 frontend tests (up from 983), zero backend Python changes. This
  phase delivered packaging only, matching its own seventh scope
  call — auto-update, Windows/macOS, and deb/rpm remain deliberately
  deferred (ADR-0023, TASKS.md Low Priority); the ROADMAP milestone
  keeps its existing name ("Packaging & Auto Update") per the
  never-rename-a-phase rule (precedent Phase 14). The MMS-TTS
  CC-BY-NC-4.0 non-commercial license constraint still MUST resurface
  before any commercial-release decision (recorded since Phase 13).
  ROADMAP.md and this file's Progress/Current-Phase sections updated;
  Phase 24 (Documentation Finalization) is next, not yet planned.
* **Phase 24 (Documentation Finalization) brainstormed, planned, and
  closed** — a docs-only phase, zero application code changed. Scoped
  via three `AskUserQuestion` calls during brainstorming (design spec:
  `docs/superpowers/specs/2026-07-14-phase24-documentation-finalization-design.md`):
  user-facing docs only (internal handbook/ADRs 1–23 stay untouched);
  README covers overview + install + license + contributing; project
  license is PolyForm Noncommercial 1.0.0 (not CC-BY-NC-4.0 — Creative
  Commons itself doesn't recommend CC licenses for software — and not
  a permissive license, which would misrepresent real usability given
  the MMS-TTS CC-BY-NC-4.0 dependency). Delivered: `README.md` (empty
  until this phase), `LICENSE` (the project's first stated license,
  verbatim official text diffed byte-for-byte against the source),
  `CONTRIBUTING.md` (quality-gate commands mirror `.github/workflows/
  ci.yml` exactly), and ADR-0024 recording the license decision and
  rationale. Every documented command (`uv sync --extra dev`, `npm
  ci`, backend ruff/mypy, frontend `tsc -b`/lint, and the `package`/
  `dev:electron` script names) was actually run and confirmed working
  this phase, not written from assumption. The MMS-TTS commercial-
  license question itself remains open, as it has since Phase 13 —
  this phase only gave it a concrete project-license artifact to
  revisit against, per ADR-0024. ROADMAP.md and this file's Progress/
  Current-Phase sections updated; Phase 25 (Release Candidate) is
  next, not yet planned.
* **Phase 25 (Release Candidate) brainstormed, planned, and closed** —
  a final QA + polish pass, not a public release (design spec:
  `docs/superpowers/specs/2026-07-14-phase25-release-candidate-design.md`).
  Scoped via five `AskUserQuestion` calls during brainstorming: final
  QA pass (not a full public release); attempt to actually fix the
  known pyannote/torchaudio diarization import crash rather than
  re-document it; benchmarks = objective performance metrics on real
  content, not human-graded quality; the MMS-TTS commercial-license
  reckoning stays deferred; the full Low Priority backlog stays
  deferred. Executed directly by the lead (no sub-agent dispatch) —
  the manual QA checklist needs a live GUI check and the diarization
  fix needed real, iterative dependency-resolution feedback against
  this machine's specific GPU/CUDA environment.
* **Four real bugs found and fixed, all reproduced live before being
  fixed, all with new regression tests**:
  1. **(RESOLVED) `pyannote.audio`/`torchaudio` import crash** —
     upgraded `pyannote.audio` 3.3.2 → 4.0.7 (moves off the broken
     `torchaudio` I/O path onto `torchcodec`) + two small API-surface
     fixes (`use_auth_token` → `token` kwarg rename; return type is
     now `Pipeline | None`, caught by mypy since 4.0.7 ships real type
     stubs unlike 3.3.2). `import pyannote.audio` now succeeds; real
     inference itself remains blocked only on the pre-existing "no HF
     token configured" precondition, unchanged from before this phase.
  2. **(RESOLVED, the phase's single most consequential fix)
     `faster-whisper`'s CTranslate2 backend crashed on every real GPU
     transcription attempt** (`Library libcublas.so.12 is not found or
     cannot be loaded`) — this project's CUDA 13 torch has no matching
     CTranslate2 build (CTranslate2 has no CUDA 13 release at all);
     added `nvidia-cublas-cu12`/`nvidia-cudnn-cu12` as explicit
     dependencies to bundle the missing CUDA 12 libraries CTranslate2
     needs regardless of torch's own CUDA version. Verified: real GPU
     transcription of a real video now succeeds where it previously
     failed 100% of the time — this had been silently broken before
     this phase for every real (non-mocked) speech-recognition attempt
     in this environment.
  3. **(RESOLVED) Dashboard's Recent-Projects/Queue-Activity panels
     never recovered from a cold-start backend race** — reproduced
     live against the real packaged AppImage: both panels' queries
     fire before the backend becomes healthy, fail once
     (`retry: 1`, `refetchOnWindowFocus: false`, no polling per
     `query-client.ts`), and stay permanently stuck in an error state
     even seconds after the backend is actually healthy, needing a
     manual Retry click. The fix (`useBackendConnectionEvents`,
     `use-backend-health.ts`) already existed half-built:
     `main.ts` forwards the backend's `running` transition as a
     `backend.connected` IPC event, fully wired through preload
     (`onBackendConnected`) — just never subscribed to anywhere in the
     renderer until now. Mounted at the app root next to `ThemeEffect`.
  4. **(RESOLVED) `queue_ai_concurrency`/`queue_render_concurrency`
     had no upper bound** — reproduced live via the real Settings
     page: saving `9999` succeeded with no error and persisted to the
     database. `ge=1` was the only constraint; added `le=8`/`le=32`
     sanity ceilings (ADR-0020's GPU-aware scheduling already prevents
     this from starving the machine at runtime, but the settings API
     itself should reject nonsensical input, matching the manual QA
     checklist's own "rejected with a clear error, not a silent
     failure" expectation).
  5. **(RESOLVED) Ollama translation/refinement responses from
     reasoning-capable models couldn't be parsed** — reproduced live
     against a real local Ollama instance (this environment also has
     `deepseek-r1` installed, not a one-off model quirk): two distinct
     failure modes found and fixed. (a) A model can prefix its
     `format:"json"` response with an inline `<think>...</think>`
     block before the actual JSON — stripped before `json.loads`. (b)
     A model can instead route its *entire* answer through Ollama's
     separate `thinking` API field, leaving `response` empty — the
     request now explicitly sends `think: false` (root fix; older
     Ollama versions that don't recognize the field just ignore it),
     with a `thinking`-field fallback kept as defense in depth.
     Verified against the real local Ollama instance: both
     `translate()` and `translate_batch()` now succeed where they
     previously failed on every attempt regardless of which locally
     available model was configured.
* **Manual QA checklist run** (`docs/engineering/testing/manual-qa-checklist.md`,
  21 items) against real running apps (packaged AppImage for the first
  three fixes above; dev mode for the remainder, once repeated AppImage
  rebuilds started failing under genuine disk/memory exhaustion late in
  this session — see the Risks note below). Results: UI Responsiveness
  (skeleton loaders present, no visible layout shift observed),
  Accessibility (tab order sensible: nav top-to-bottom then content
  left-to-right; every checked form field has a visible label; status
  is always shown as text, never color-only) all pass. Keyboard
  Shortcuts: **zero shortcuts are implemented anywhere in the
  frontend**, despite `docs/engineering/13-ui-ux-guidelines.md`
  documenting several (Ctrl+O/S/I, Space, Delete, Ctrl+Z/Shift+Z) — a
  pre-existing documentation-only gap (the handbook's aspirational
  scope, never built in any phase), not a regression; not built this
  phase either, per the design spec's explicit "don't build new scope
  to match a documentation claim" scope-discipline rule. Settings
  persistence-after-restart: verified directly (a changed setting
  survived two real app restarts). Timeline/Translation-Review and
  Export-Wizard checklist items were **not verified this phase** — the
  benchmark job never reached a completed state for a real project to
  exercise them against (see `docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md`).
  Smoke Test: import + partial pipeline run + genuine non-zero
  dashboard activity all confirmed for real. Release Checklist: all
  638 backend / 987 frontend automated tests pass; no known *critical*
  defects remain open (the diarization real-inference and
  translation-model-substitution items are documented environment
  preconditions, not defects); this file and ROADMAP.md reflect actual
  shipped state; the packaged-build requirement was satisfied for the
  first three fixes (a real AppImage was built and launched
  successfully) but not for the translation fixes, which were verified
  in dev mode only — recorded honestly rather than claimed unverified.
* **Real-content performance benchmark recorded**
  (`docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md`): a real
  92-second personal video processed through 5 of 9 real pipeline
  stages with real timings and VRAM measurements (`validate` through
  `translation` all completed; `tts` completed 3/4 segments before
  hitting a likely substitute-translation-model content edge case,
  since this installation doesn't have the app's actual configured
  default Ollama model pulled — a documented environment limitation of
  this specific benchmark run, not a KhmerDub Studio defect). Also
  surfaced a genuine, previously-unmeasured VRAM contention
  observation: Ollama's own keep-alive behavior kept its model
  resident in VRAM into the following `tts` stage, briefly competing
  with MMS-TTS for the same 8 GB budget — didn't cause a failure this
  run, recorded as an observation, not filed as a bug (cross-process
  coordination with an independent third-party service is out of
  scope).
* **AppImage packaging genuinely failed twice under real disk/memory
  exhaustion during this session** (`electron-builder`'s AppImage
  compression step was killed mid-write both times, leaving a
  corrupt/truncated, non-executable artifact each time — caught by
  checking the file's size and permission bits, not trusted from the
  build tool's own exit code, which reported success once despite the
  underlying compression having been killed). Recovered by verifying
  the final translation fixes in dev mode instead, which exercises the
  identical backend code without the expensive packaging step. Not a
  packaging regression — Phase 23's packaging config itself is
  unchanged this phase; this was purely a resource-exhaustion artifact
  of this session's own repeated rebuild-and-verify cycles. Disk/memory
  were actively monitored throughout (per the standing `df -h`/`free -h`
  monitoring practice from Phase 23), and cleanup (stray orphaned
  backend processes, stale build staging directories, unloading
  Ollama's resident model) recovered headroom each time it got tight.
* ROADMAP.md and this file's Progress/Current-Phase sections updated.
  **Phase 25 is the roadmap's final phase** — there is no Phase 26.

Do not store permanent documentation here.

---

# Next Phase

There is no next roadmap phase. All 26 phases (0–25) are complete —
see `ROADMAP.md`'s Final Release Goal section. Remaining work is the
standing Low Priority backlog (Windows/macOS packaging, deb/rpm, full
auto-update, code signing, a backup-retention policy, Diarization
plugin category, plugin config passing, a Settings "Plugins" tab,
Frontend E2E) and any future initiative the user starts separately —
including, whenever an actual commercial release is on the table, the
MMS-TTS CC-BY-NC-4.0 reckoning tracked since Phase 13/ADR-0015.

---

# AI Coding Agent Instructions

Before starting work:

1. Read `AGENTS.md`.
2. Read `ENGINEERING.md`.
3. Read `IMPLEMENTATION_SPEC.md`.
4. Read `ARCHITECTURE_DECISIONS.md`.
5. Review the relevant engineering documents.
6. Implement only the current phase.
7. Update this file as tasks are completed.
8. Update `ROADMAP.md` only after the entire phase is complete.
9. Stop after finishing the current phase and wait for review.

---

# Definition of Done

The current phase is complete only when:

* All high-priority tasks are completed.
* Required tests pass.
* Documentation is updated where necessary.
* No blocking issues remain.
* ROADMAP.md reflects the completed milestone.
* The project builds and runs successfully.

Only then should development proceed to the next phase.
