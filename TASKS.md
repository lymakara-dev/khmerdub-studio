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

**Phase 2 — Frontend Foundation**

Status

🟡 In Progress

---

# Sprint Goal

Build the frontend foundation: the Electron + React application shell and its
communication with the backend.

Definition of Done

* Electron application starts successfully.
* React application renders inside Electron.
* Vite dev and production builds succeed.
* Tailwind CSS and shadcn/ui are operational.
* Zustand and TanStack Query are configured.
* Renderer communicates with the backend through secure IPC only.
* TypeScript compiles with no errors.

---

# Work Packages

Work is split into packages assigned to sub-agents. Packages must respect the
folder structure in handbook part 03 and the architecture in part 06.

## WP-1 — React Application Scaffold (blocking; must land first)

* [x] Initialize `frontend/` with Vite + React + TypeScript
* [x] Create folder structure per handbook part 03 (`src/app`, `pages`, `components`, `features`, `hooks`, `services`, `store`, `styles`, `types`, `utils`)
* [x] Configure Tailwind CSS
* [x] Configure shadcn/ui
* [x] Configure React Router
* [x] Create base application layout per handbook part 06
* [x] TypeScript strict mode; build passes

## WP-2 — Electron Shell (depends on WP-1)

* [ ] Create `frontend/electron/` main process
* [ ] Create preload script (contextIsolation on, nodeIntegration off)
* [ ] Typed IPC channels per handbook part 12
* [ ] Backend process management (spawn, health check, shutdown)
* [ ] Window management (dev and production loading)

## WP-3 — State & Data Layer (depends on WP-1)

* [ ] Configure Zustand store structure
* [ ] Configure TanStack Query client
* [ ] Create backend API service layer (success/error envelope per handbook part 20)
* [ ] Zod schemas for API responses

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
  the current phase is Frontend Foundation.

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

Do not store permanent documentation here.

---

# Next Phase

**Phase 3 — Electron Foundation** (per `ROADMAP.md` v2.0)

Do not begin this phase until Phase 2 is complete.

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
