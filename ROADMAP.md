# ROADMAP.md

# KhmerDub Studio Roadmap

Version: 2.0

Status: Active Development

---

# Purpose

This roadmap tracks the long-term implementation progress of KhmerDub Studio.

It records milestone completion only.

Implementation details, architecture, coding standards, and specifications are maintained separately.

Progress is updated only after a phase is fully completed and reviewed.

---

# Project Progress

| Phase | Milestone                      | Status        |
| ----- | ------------------------------ | ------------- |
| 0     | Documentation & Planning       | ✅ Complete    |
| 1     | Backend Foundation             | ✅ Complete    |
| 2     | Frontend Foundation            | ✅ Complete    |
| 3     | Electron Foundation            | ✅ Complete    |
| 4     | Database & Persistence         | ✅ Complete    |
| 5     | Project Management             | ⬜ Not Started |
| 6     | Queue Engine                   | ⬜ Not Started |
| 7     | Video Import                   | ⬜ Not Started |
| 8     | FFmpeg Core Pipeline           | ⬜ Not Started |
| 9     | Speech Recognition             | ⬜ Not Started |
| 10    | Speaker Analysis               | ⬜ Not Started |
| 11    | Translation Engine             | ⬜ Not Started |
| 12    | Khmer Refinement               | ⬜ Not Started |
| 13    | Text-to-Speech                 | ⬜ Not Started |
| 14    | Timeline Editor                | ⬜ Not Started |
| 15    | Audio Synchronization          | ⬜ Not Started |
| 16    | Rendering Pipeline             | ⬜ Not Started |
| 17    | Asset Management               | ⬜ Not Started |
| 18    | Settings & Provider Management | ⬜ Not Started |
| 19    | Performance Optimization       | ⬜ Not Started |
| 20    | Testing & Quality Assurance    | ⬜ Not Started |
| 21    | Plugin System                  | ⬜ Not Started |
| 22    | Packaging & Auto Update        | ⬜ Not Started |
| 23    | Documentation Finalization     | ⬜ Not Started |
| 24    | Release Candidate              | ⬜ Not Started |

---

# Current Sprint

Current Phase

**Phase 5 — Project Management**

Status

⬜ Not Started

The active implementation tasks for this phase are tracked in `TASKS.md`.

---

# Completed Milestones

## Phase 0 — Documentation & Planning

Status

✅ Complete

Deliverables

* Repository structure
* Engineering Handbook
* Implementation Specification
* Architecture Decision Records
* AI Agent Guide
* Roadmap
* Active Task Tracker
* Technical Specifications
* Development standards

## Phase 1 — Backend Foundation

Status

✅ Complete

Deliverables

* FastAPI application with lifecycle management
* Configuration system (environment variables, `KHMERDUB_` prefix)
* Structured JSON logging with request ID correlation
* SQLAlchemy + Alembic + SQLite with foreign key enforcement
* Versioned API (`/api/v1`) with `/health` and `/system` endpoints
* OpenAPI / Swagger UI
* Request context middleware and structured error envelopes
* Test suite (pytest), `ruff` and `mypy --strict` clean

## Phase 2 — Frontend Foundation

Status

✅ Complete

Deliverables

* Vite + React + TypeScript application (strict mode), folder structure per handbook part 03
* Tailwind CSS and shadcn/ui operational; base application layout per handbook part 06
* React Router with lazy-loaded pages
* Electron shell: main process, sandboxed preload (context isolation on), window management
* Backend process management (spawn, health check, graceful shutdown)
* Typed IPC contract per handbook part 12 with sender validation
* Zustand store and TanStack Query client
* Backend API service layer with Zod validation of the part 20 envelope
* IPC data bridge: renderer data requests travel Component → Service → IPC Client → Electron Main → Backend (HTTP fallback only outside Electron)
* Quality gate: `tsc` clean, Vite and Electron builds pass, oxlint clean; live integration check (Electron boot → backend spawn → /system over IPC) passed

## Phase 3 — Electron Foundation

Status

✅ Complete

Deliverables

* Native file dialogs (Open Project, Save Project, Import Videos, Export Folder) over typed, sender-validated IPC; main-process-only dialog invocation with path sanitization per handbook part 12
* Native application menu with keyboard accelerators (parts 13/21)
* Window size/position persisted to `userData` and restored on launch
* Main-process file logging under `userData/logs`, flushed on shutdown
* App identity fixed: `productName: KhmerDub Studio` (stable `userData` path)
* Frontend test stack decided and recorded (ADR-0006: Vitest + React Testing Library); `npm test` runs headlessly
* IPC contract tests for every registered channel; unit tests for renderer clients (both transports), main-process backend client, handler sender validation, and dialog path sanitization — 108 tests
* Quality gate: `npm test` 108/108, `tsc -b` clean, Vite and Electron builds pass, oxlint clean; live check (Electron boot → menu → backend spawn → /system over IPC → dialogs exposed → graceful quit persisting window state and flushing logs) passed

## Phase 4 — Database & Persistence

Status

✅ Complete

Deliverables

* Full application schema per handbook part 19: 15 SQLAlchemy 2.x typed ORM models (projects, videos, jobs, stage checkpoints, transcripts, segments, speakers, translations, voice assignments, TTS outputs, render jobs, assets, settings, cache entries, logs) with UUID primary keys, timestamps, RESTRICT-delete/CASCADE-update foreign keys, spec'd unique constraints, and a justified index set
* Reversible Alembic migration on the Phase 1 baseline; upgrade → downgrade → upgrade integrity test
* Domain layer per part 05: entity dataclasses and 8 aggregate repository interfaces with no FastAPI/SQLAlchemy imports; SQLite implementations with unit-of-work transactions (`session_scope`), ordered subtree deletes, settings/cache upserts, batch inserts, N+1 guard
* Automatic pre-migration backup via the SQLite backup API (failure aborts migration); integrity helpers: foreign-key check, orphan detection, expired-cache cleanup
* Quality gate: `ruff` clean, `mypy --strict` clean (79 files), `pytest` 42 passed

---

# Phase Completion Rules

A phase is considered complete only when:

* All implementation tasks are finished.
* Code builds successfully.
* Tests pass.
* Documentation is updated.
* Architecture remains compliant.
* Code review is completed.
* Changes are committed.

---

# Status Legend

| Symbol | Meaning      |
| ------ | ------------ |
| ⬜      | Not Started  |
| 🟡     | In Progress  |
| 🔍     | Under Review |
| ✅      | Completed    |
| ⛔      | Blocked      |

---

# Next Milestone

**Phase 5 — Project Management**

Primary deliverables are defined in `TASKS.md` when the phase is planned.

Implementation details are defined in:

* `IMPLEMENTATION_SPEC.md`
* `TASKS.md`
* `docs/specifications/`

---

# Final Release Goal

KhmerDub Studio Version 1.0

Features

* Professional desktop application
* Queue processing
* AI-powered translation
* Natural Khmer dubbing
* Timeline editor
* GPU-accelerated rendering
* Cloud and local AI providers
* Cross-platform packaging
* Plugin-ready architecture

Release only after every roadmap milestone is complete.
