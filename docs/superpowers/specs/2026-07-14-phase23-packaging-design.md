# Phase 23 — Packaging & Auto Update: Design

Date: 2026-07-14
Status: Approved (brainstormed with user via `AskUserQuestion`, all scope calls confirmed individually)

## Purpose

Produce a real, working Linux AppImage a user can install and run
without needing `uv`, Python, or this repository's source checkout on
their machine — the first genuine "reliable desktop release" per the
engineering handbook's Release Goals
(`docs/engineering/16-deployment-roadmap.md`).

The handbook's full aspirational scope for this milestone (multi-
platform installers, code signing, full auto-update infrastructure
with signed metadata/rollback/delta updates, a project-file schema-
migration framework) is far larger than this phase delivers — matching
this project's established pattern of scoping every phase down from
the handbook's aspirational text via explicit choices with the user,
not silently. **This phase delivers packaging only; auto-update is
entirely deferred** — the ROADMAP milestone keeps its existing name
("Packaging & Auto Update") per this project's standing rule against
renaming a phase's milestone even when delivered scope is narrower
(precedent: Phase 14 "Timeline Editor"), documented here and in the
phase's own Deliverables prose rather than by inventing a new name.

## The central technical problem

The backend is currently spawned via `uv run --extra dev python -m
uvicorn backend.app.main:app ...` (`frontend/electron/config.ts`,
`createShellConfig`) — a pure development mechanism requiring `uv`,
Python 3.13, and the full source checkout (`cwd: repoRoot`) on the
machine. There is no existing mechanism for running the backend
without them. The AI dependency stack is also heavy (torch+CUDA,
faster-whisper, pyannote's dependency tree, transformers/MMS-TTS) —
flagged as a packaging risk as early as the Phase 10 sprint notes.
Every other decision in this phase follows from how this gets solved.

## Scope calls

**Seven scope calls**, each confirmed individually with the user
before design:

1. **Python bundling: a portable Python + venv as an Electron
   `extraResource`.** Not PyInstaller/Nuitka freezing (real,
   undocumented friction with PyTorch/CUDA's dynamic loading — would
   need its own spike to de-risk, not appropriate to commit to
   sight-unseen) and not "require a system Python" (doesn't fulfill
   the handbook's actual goal of a self-contained release). Stays
   close to how the app already runs in dev — same `uvicorn` entry
   point, same code — the only change is where the interpreter and
   installed packages come from.
2. **Platform: Linux only this phase.** The only platform with a real
   machine to both build AND verify on, including the GPU-dependent
   bundled CUDA/torch stack. Windows/macOS would be cross-compile-only
   without ever actually launching the result — deferred to a future
   phase once Linux packaging is proven, not silently dropped.
3. **Format: AppImage only.** electron-builder's simplest Linux
   target — a single portable executable, no package-manager
   maintainer-script/dependency-metadata work. deb/rpm deferred.
4. **Auto-update: deferred entirely.** Needs a real distribution
   decision (update feed hosting) and, for trustworthiness, code
   signing — neither exists yet, and deciding them under this phase
   would be premature. Revisit once there's an actual release to
   auto-update *to*.
5. **DB migration safety: already solved, verified not assumed —
   nothing new needed this phase.** `create_pre_migration_backup()`
   (`backend/app/infrastructure/database/backup.py`, part 19) already
   runs unconditionally before every Alembic migration attempt,
   copying the live SQLite file into a timestamped `backups/`
   subdirectory beside it (skipping cleanly for a non-SQLite URL, an
   in-memory DB, a not-yet-existing file, or a schema-less file), and
   is already covered by `backend/tests/integration/test_backup.py`.
   Packaging introduces no new risk here beyond what this mechanism
   already protects against — ADR-0007's no-project-file design means
   the handbook's "Project File Compatibility" section doesn't apply
   as literally written, but "Backup Strategy" was, in fact, already
   built. Caught by grepping for existing backup infrastructure before
   writing the plan, after having initially assumed (incorrectly, in
   the first ADR draft) that this needed new code.
6. **CI: a new packaging job, artifact only, no release publish.**
   Extends the existing `.github/workflows/ci.yml` (Phase 21) to build
   the AppImage and upload it via `actions/upload-artifact` on a Linux
   runner — proves the package builds reproducibly outside this one
   dev machine, without yet deciding how end users actually download
   it (a distribution decision, separate from "does packaging work").
7. **Bundled torch: CUDA-enabled, matching dev.** The packaged
   AppImage behaves identically to the dev environment on this
   machine — real GPU-accelerated inference, consistent with
   everything Phase 20 built GPU-aware scheduling for. Installer size
   will be several GB; an accepted, visible tradeoff of shipping a
   genuinely capable local-AI desktop app, not a packaging mistake to
   hide. CPU-only was rejected: it would be a real, severe performance
   regression versus multiple phases' worth of GPU optimization work.
   Note: a CUDA-enabled torch wheel does not *require* an NVIDIA GPU to
   be present to import or run — `torch.cuda.is_available()` simply
   returns `False` and every provider already falls back to CPU
   (existing behavior, unrelated to packaging); "CUDA-enabled" affects
   wheel size and acceleration when a compatible GPU exists, not
   whether the packaged app runs at all on a machine without one.

## Architecture

Two pieces. **(A)** A build-time step (`scripts/build_python_runtime.sh`,
new) uses `uv` to produce a relocatable, production-only Python 3.13
runtime (`--extra dev` excluded — no pytest/ruff/mypy shipped) with
CUDA-enabled torch into `dist/python-runtime/`. **(B)** `electron-builder`
packaging bundles that directory as an `extraResource` alongside the
compiled Electron/frontend code, producing a Linux AppImage.

At runtime, `createShellConfig(isPackaged)` — which already threads
`isPackaged` through today, unused for this purpose — branches: dev
mode keeps spawning `uv run --extra dev python -m uvicorn ...` (`cwd:
repoRoot`) exactly as now; packaged mode spawns
`<resourcesPath>/python-runtime/bin/python -m uvicorn
backend.app.main:app ...` instead.

Packaging also surfaces a real, necessary consequence: an AppImage's
mount is read-only, so `Settings.data_directory` (currently
`Path("backend/data")`, relative to cwd) cannot stay a relative
dev-tree path in packaged mode — it must resolve to a writable
per-user location. `main.ts` already uses Electron's
`app.getPath("userData")` for logs (existing precedent) — the same
mechanism extends to the backend's data directory via a new
`KHMERDUB_DATA_DIR` env var passed at spawn time, following the
existing `KHMERDUB_`-prefixed convention already used for host/port.

## Components

- **`scripts/build_python_runtime.sh`** (new): `uv`-driven build of a
  relocatable Python 3.13 + this project's production dependencies
  (CUDA torch included) into `dist/python-runtime/`.
- **`frontend/package.json`**: new `electron-builder` dev dependency +
  a `build` config (appId, productName, Linux AppImage target,
  `files`, `extraResources: dist/python-runtime → resources/python-runtime`,
  icon from the existing `assets/` directory) + a `package` script:
  build backend runtime → `build` (frontend) → `build:electron` →
  `electron-builder`.
- **`frontend/electron/config.ts`** (`createShellConfig`, modified):
  packaged-mode branch for `spawn.command`/`spawn.args`/`spawn.cwd`
  (bundled interpreter path relative to `process.resourcesPath`) and a
  new `KHMERDUB_DATA_DIR` entry in the spawned environment, sourced
  from `app.getPath("userData")`.
- **`backend/app/config/settings.py`**: no field changes —
  `data_directory` is already a plain `Settings` field; packaged mode
  supplies it via the `KHMERDUB_DATA_DIR` env var (existing
  `env_prefix="KHMERDUB_"` mechanism). Not added to the settings
  registry whitelist — it's environment-supplied at spawn time, not
  user-tunable.
- **No backend Python changes for migration safety** —
  `create_pre_migration_backup()` already exists, already runs
  unconditionally in `run_database_migrations()`, and already has
  test coverage. Nothing to build here.
- **New CI job** (`.github/workflows/ci.yml` or a dedicated
  `package.yml`), Linux runner only: runs the packaging pipeline,
  uploads the AppImage via `actions/upload-artifact` — build-succeeds
  verification, no release publish.

## Data flow & error handling

Dev-vs-packaged is a single branch point: `app.isPackaged` flows into
the already-existing `createShellConfig(isPackaged)` parameter — no
new config-passing mechanism, just new branches inside a function that
already takes this exact input. `BackendSpawnConfig` currently has no
`env` field, and `backend-manager.ts`'s `spawn()` call passes none
(Node defaults to inheriting `process.env`, which has no
`KHMERDUB_DATA_DIR` today) — checked directly, not assumed. Threading
the new env var needs one small, explicit addition: `BackendSpawnConfig`
gains an optional `env?: Readonly<Record<string, string>>`, and
`backend-manager.ts`'s `spawn()` call merges it over `process.env`
(`{ ...process.env, ...this.config.spawn.env }`) — a one-line change
to an existing call, not new logic; `config.ts` remains the only file
with new *branching* logic. Migration-time backup already
runs unconditionally at every startup via the existing
`create_pre_migration_backup()` call inside `run_database_migrations()`
— no new code, no new call site. If the bundled runtime is missing or
broken, the existing `backend-manager.ts` `BACKEND_START_FAILED` error
path already surfaces this to the renderer as a structured error — no
new error-handling code needed there either.

## Testing

`config.ts` and `backend-manager.ts` both currently have **zero** test
coverage (confirmed — neither `config.test.ts` nor
`backend-manager.test.ts` exists). This phase adds the first tests for
both, scoped to the new packaged/dev branching logic and the new env
merge respectively — not a retroactive full-coverage pass of either
file. No new backend tests are needed for migration
safety — `test_backup.py` already covers `create_pre_migration_backup()`
directly. The build-time bundling script itself is not meaningfully
unit-testable; its real verification is the phase's own end-to-end
smoke check: build the actual AppImage, launch it standalone (not via
`npm run dev:electron`), and confirm it spawns its bundled backend and
reaches a working state (health check green, UI loads) — this phase's
equivalent of the established CDP live-check tradition, adapted to
prove the packaged artifact itself works, which is the entire point of
this phase.

## Explicitly deferred (not this phase)

- Windows and macOS packaging.
- deb/rpm/other Linux formats.
- Auto-update (electron-updater, update feed, signed metadata,
  rollback, delta updates, user consent/disable toggle).
- Code signing (moot for an unsigned Linux AppImage this phase; will
  matter once Windows/macOS or auto-update are in scope).
- A full project-file/schema-migration framework — superseded by
  ADR-0007's no-project-file, database-authoritative design; the
  already-existing `create_pre_migration_backup()` mechanism is this
  project's right-sized answer to the real risk that decision leaves,
  and needed no new work this phase.
- A GitHub Release / public distribution channel — this phase proves
  the package *builds*, not how it reaches an end user.
- Formal "staging" build profile — dev vs. packaged (`isPackaged`,
  already existing) is the only distinction this project needs at its
  current single-developer, pre-1.0 stage.
