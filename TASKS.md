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

⬜ Not Started (awaiting phase planning)

---

# Sprint Goal

Phase 2 is complete. The Phase 3 sprint goal and work packages are defined
when the phase is planned against `ROADMAP.md` v2.0 and the handbook.

Phase 2 Definition of Done — all met:

* Electron application starts successfully. ✅
* React application renders inside Electron. ✅
* Vite dev and production builds succeed. ✅
* Tailwind CSS and shadcn/ui are operational. ✅
* Zustand and TanStack Query are configured. ✅
* Renderer communicates with the backend through secure IPC only. ✅
* TypeScript compiles with no errors. ✅

---

# Work Packages

Work is split into packages assigned to sub-agents. Packages must respect the
folder structure in handbook part 03 and the architecture in part 06.

Phase 3 work packages are defined at phase planning. The Phase 2 packages
below are complete and kept until the Phase 3 sprint replaces them.

## WP-1 — React Application Scaffold (blocking; must land first)

* [x] Initialize `frontend/` with Vite + React + TypeScript
* [x] Create folder structure per handbook part 03 (`src/app`, `pages`, `components`, `features`, `hooks`, `services`, `store`, `styles`, `types`, `utils`)
* [x] Configure Tailwind CSS
* [x] Configure shadcn/ui
* [x] Configure React Router
* [x] Create base application layout per handbook part 06
* [x] TypeScript strict mode; build passes

## WP-2 — Electron Shell (depends on WP-1)

* [x] Create `frontend/electron/` main process
* [x] Create preload script (contextIsolation on, nodeIntegration off)
* [x] Typed IPC channels per handbook part 12
* [x] Backend process management (spawn, health check, shutdown)
* [x] Window management (dev and production loading)

## WP-3 — State & Data Layer (depends on WP-1)

* [x] Configure Zustand store structure
* [x] Configure TanStack Query client
* [x] Create backend API service layer (success/error envelope per handbook part 20)
* [x] Zod schemas for API responses

## WP-4 — IPC Data Bridge (integration; depends on WP-2 + WP-3)

* [x] Main-process backend client proxies data requests for the existing endpoints (health, system) over validated IPC channels per part 12
* [x] Renderer service layer routes through `window.khmerdub` when running in Electron (HTTP fallback only outside Electron, e.g. tests)
* [x] Zod validation of payloads remains in the renderer service layer
* [x] Live integration check: Electron boots → backend spawns → renderer fetches /system data via IPC

---

# Low Priority

* [ ] Improve startup logging (carried from Phase 1)
* [ ] Improve developer documentation (carried from Phase 1)
* [ ] Optimize startup time (carried from Phase 1)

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
