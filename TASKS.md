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

**Phase 3 — Electron Foundation**

Status

🟡 In Progress

---

# Sprint Goal

Complete the Electron desktop foundation: the handbook part 12 main-process
responsibilities not covered by the Phase 2 minimal shell (native file
dialogs, application menu, window state persistence, file logging), and the
frontend test foundation required by parts 12 and 14.

Definition of Done

* Renderer can open the four part 12 native dialogs (Open Project, Save
  Project, Import Videos, Export Folder) through typed, sender-validated IPC.
* Native application menu with working keyboard accelerators (parts 13/21).
* Window size/position persist across restarts.
* Main-process logs are written to disk and flushed on shutdown (part 12).
* Frontend test runner is configured (ADR recorded); IPC contract tests and
  unit tests for the service/IPC layers pass via `npm test`.
* TypeScript compiles with no errors; Vite and Electron builds pass; lint
  clean; live check in Electron passes.

---

# Work Packages

Work is split into packages assigned to sub-agents. Packages must respect the
folder structure in handbook part 03 and the architecture in part 06.

## WP-1 — Native File Dialogs (parallel with WP-2)

* [x] `dialog:*` IPC channels for Open Project, Save Project, Import Videos, Export Folder (part 12, File Dialogs) — typed contract entries, preload methods, sender-validated handlers
* [x] Native dialogs invoked from the main process only; renderer receives sanitized absolute paths (or a cancelled result), never file contents
* [x] Path sanitization per part 12 (Security) before returning results
* [x] Dialog operations logged (part 12, Logging)

## WP-2 — Desktop Shell Services (parallel with WP-1)

* [x] Native application menu with keyboard accelerators; shortcuts displayed in menus (parts 13/21, Menu Bar)
* [x] Window state persistence: size/position saved to `userData` and restored on launch
* [x] Main-process file logging under `userData/logs` with flush on shutdown (part 12, Shutdown/Logging; closes the "improve startup logging" carry-over)

## WP-3 — Frontend Test Foundation (depends on WP-1 + WP-2)

* [x] ADR-0006 records the frontend test stack decision
* [x] Test runner configured; `npm test` runs headlessly
* [x] IPC contract tests: every registered channel has contract coverage (part 12, Testing)
* [x] Unit tests for `ipc-client` / `api-client` (both transports, error mapping) and main-process `backend-client`, handler sender validation, dialog path sanitization
* [x] Quality gate extended: `npm test` joins tsc/lint/builds

---

# Low Priority

* [x] Improve startup logging (carried from Phase 1; closed by WP-2 file logging)
* [ ] Improve developer documentation (carried from Phase 1)
* [ ] Optimize startup time (carried from Phase 1)
* [ ] Harden dev-mode startup: `loadURL` rejection when the Vite dev server
  is down escapes `runApplication` as an unhandled rejection (shell still
  quits cleanly; reported by WP-2)

---

# Blocked

None

---

# Risks

* `IMPLEMENTATION_SPEC.md` uses an older phase numbering (its "Phase 2" is
  Project Management). `ROADMAP.md` v2.0 and this file govern phase order:
  the current phase is Phase 3 — Electron Foundation.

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

Do not store permanent documentation here.

---

# Next Phase

**Phase 4 — Database & Persistence** (per `ROADMAP.md` v2.0)

Do not begin this phase until Phase 3 is complete.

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
