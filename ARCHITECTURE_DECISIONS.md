# ARCHITECTURE_DECISIONS.md

# KhmerDub Studio Architecture Decision Record (ADR)

Version: 1.0

Status: Active

---

# Purpose

This document records every major architectural decision made during the lifetime of KhmerDub Studio.

Its purpose is to explain **why** a decision was made, not simply **what** was implemented.

Every contributor, including AI coding agents, must read this document before proposing architecture changes.

---

# Decision Rules

Create a new Architecture Decision Record when changing:

* System architecture
* Technology stack
* Database architecture
* AI providers
* Processing pipeline
* Queue engine
* Plugin system
* API contracts
* IPC contracts
* Storage architecture
* Rendering pipeline
* Security model

Minor implementation details do not require an ADR.

---

# ADR Template

Every decision must follow this structure.

```text
ADR-XXXX

Title

Date

Status

Context

Decision

Alternatives Considered

Consequences

Migration Strategy

Related Documents
```

---

# Status Values

Allowed values:

* Proposed
* Accepted
* Deprecated
* Superseded
* Rejected

Only one decision should remain active when multiple ADRs cover the same topic.

---

# ADR-0001

Title

Adopt Clean Architecture

Status

Accepted

Date

2026-07-03

---

## Context

KhmerDub Studio is expected to grow into a large desktop application with multiple AI providers, rendering pipelines, and plugin support.

Business logic must remain independent from UI frameworks and infrastructure.

---

## Decision

The application adopts Clean Architecture.

Layers:

Presentation

↓

Application

↓

Domain

↓

Infrastructure

Dependencies always point inward.

---

## Alternatives Considered

Monolithic MVC

Rejected due to tight coupling.

Feature-first without architecture

Rejected due to scalability concerns.

---

## Consequences

Benefits

* Easier testing
* Modular providers
* Replaceable infrastructure
* Stable domain model

Costs

* More boilerplate
* Additional interfaces

---

## Related Documents

02 System Architecture

05 Backend Architecture

---

# ADR-0002

Title

SQLite as Primary Database

Status

Accepted

Date

2026-07-03

---

## Context

The application targets desktop users.

No server installation should be required.

---

## Decision

SQLite is the primary application database.

Media remains on disk.

SQLite stores metadata only.

---

## Alternatives

PostgreSQL

Rejected due to deployment complexity.

MongoDB

Rejected due to lack of transactional requirements.

---

## Consequences

Benefits

Simple deployment

Fast startup

Portable projects

Costs

Limited concurrent writes

---

## Related Documents

11 Database Design

19 Database ERD

---

# ADR-0003

Title

Provider Pattern

Status

Accepted

Date

2026-07-03

---

## Context

AI providers change frequently.

Users require both cloud and local models.

---

## Decision

Every provider implements a common interface.

Examples

SpeechProvider

TranslationProvider

TTSProvider

Providers are resolved through a registry.

---

## Consequences

Benefits

Provider independence

Plugin support

Runtime switching

---

## Related Documents

08 Provider System

18 Provider SDK

---

# ADR-0004

Title

Single Active AI Pipeline

Status

Accepted

---

## Context

Target hardware

RTX 4070 Laptop

8 GB VRAM

Running multiple large models simultaneously would reduce stability.

---

## Decision

Only one heavy AI inference pipeline runs at a time.

Rendering may execute concurrently only when resource limits allow.

---

## Consequences

Benefits

Stable memory usage

Predictable performance

Lower crash risk

Costs

Lower throughput

---

## Related Documents

07 AI Pipeline

10 Queue System

23 AI Model Benchmark Guide

---

# ADR-0005

Title

Electron + React + FastAPI

Status

Accepted

---

## Context

Desktop application requires native integration while maintaining a modern web-based UI.

---

## Decision

Electron hosts the application.

React renders the UI.

FastAPI executes backend services.

Communication occurs through IPC and HTTP.

---

## Consequences

Benefits

Clear separation

Modern frontend

Python AI ecosystem

---

## Related Documents

05 Backend

06 Frontend

12 Electron IPC

20 API & IPC

---

# ADR-0006

Title

Frontend Test Stack: Vitest + React Testing Library

Date

2026-07-05

Status

Accepted

---

## Context

Handbook parts 12 (Testing) and 14 (Testing Strategy) require IPC contract
tests, unit tests, and renderer integration tests with coverage targets, but
no document names a frontend test framework. The frontend is built with Vite
and TypeScript strict mode; the Electron main process is compiled with a
separate tsconfig.

---

## Decision

Vitest is the test runner for all frontend code (renderer and Electron main
process units).

React Testing Library (with jsdom) drives renderer component and hook tests.

Main-process modules are tested in Vitest's node environment with Electron
APIs mocked; end-to-end Electron testing remains out of scope until the
Testing & Quality Assurance phase.

---

## Alternatives Considered

Jest — rejected: requires a parallel transform pipeline next to Vite,
duplicating build configuration that Vitest reuses natively.

Playwright — deferred: end-to-end tooling; does not replace unit/contract
tests and belongs to the Testing & Quality Assurance phase.

---

## Consequences

Benefits

Shares Vite's config and module resolution

Fast watch mode; native TypeScript and ESM support

One runner for renderer and main-process units

Risks

Electron APIs must be mocked in unit tests; contract fidelity is covered by
typed contracts plus later e2e work.

---

## Migration Strategy

None required — first test framework in `frontend/`.

---

## Related Documents

12 Electron IPC (Testing)

14 Testing Strategy

---

# ADR-0007

Title

Database-Authoritative Projects (No Project File in v1)

Date

2026-07-06

Status

Accepted

---

## Context

Phase 5 implements project management (create, open, save, delete, recent).
Handbook parts 11/19 make SQLite the store for project metadata, with a
`root_path` pointing at the project's media directory. Part 12 reserves
Open/Save Project native dialogs, and Phase 3 deferred the project file
extension question to this phase. Part 20 defines five `/projects` REST
endpoints and four `project:*` IPC commands, and the part 19 `projects`
table has no recency column.

---

## Decision

Projects are database records; no on-disk project file format is introduced
in v1.

Opening a project means selecting a database record (from the library or
recent list) and loading it into application state. Creating a project
takes a name and a root directory. Saving persists pending edits through
`PATCH /projects/{id}`; because writes commit as they happen, `project:save`
is an explicit flush of unsaved UI state, not a file write. `project:close`
clears the active project from application state.

Recency is tracked in a nullable `last_opened_at` column on `projects`
(migration on top of the Phase 4 schema). Opening a project sets it;
the recent list is the project list ordered by `last_opened_at` descending.
No REST endpoints beyond part 20's five are added: `last_opened_at` is
updated through `PATCH /projects/{id}` with a server-set timestamp trigger
field, never a client-supplied time.

The part 12 Open/Save Project dialogs remain path pickers, reserved for
project metadata export/import (part 11, Backups) in a later phase.

---

## Alternatives Considered

On-disk project file (e.g. `.kdub`) — rejected for v1: duplicates the
database as a source of truth, and parts 11/19 already commit all project
metadata to SQLite; a portable export format belongs to the backup/export
work.

Dedicated `POST /projects/{id}/open` endpoint — rejected: part 20's
endpoint list is the contract; recency fits within PATCH semantics.

---

## Consequences

Benefits

One source of truth; no file/database synchronization

Recent projects work with a single indexed column

Part 20's API surface stays unchanged

Risks

Projects are not portable between machines until an export format exists;
mitigated by the deferred metadata export deliverable.

---

## Migration Strategy

One reversible Alembic migration adds `last_opened_at` (nullable, indexed)
to `projects`.

---

## Related Documents

11 Database Design (Backups)

12 Electron IPC (File Dialogs)

19 Database ERD & Schema Specification

20 API & IPC Specification

---

# ADR-0008

Title

Queue Vocabularies, Priority Encoding, and Event Stream Endpoint

Date

2026-07-06

Status

Accepted

---

## Context

Phase 6 implements the queue engine. Part 10 defines the job lifecycle,
four priority levels, and nine processing stages, but part 19 deliberately
left `jobs.status`, `jobs.stage`, and the integer `jobs.priority` without
canonical values (Phase 4 ruling: vocabularies belong to the Queue Engine
phase). Part 20 mandates SSE between Electron and FastAPI but names no
endpoint.

---

## Decision

Job status values (lowercase strings): `created`, `validating`, `waiting`,
`running`, `paused`, `completed`, `failed`, `cancelled`. Part 10's RESUMED
is an event, not a stored state — resuming transitions `paused` back to
`waiting` (rescheduled) and is published as an event.

Stage values (lowercase snake_case, part 10 order): `validate`,
`extract_audio`, `speech_recognition`, `speaker_detection`, `translation`,
`tts`, `audio_alignment`, `rendering`, `export`.

Priority encoding on the part 19 integer column, spaced for future
insertions: `low = 0`, `normal = 10`, `high = 20`, `critical = 30`.
Higher values are selected first; the model default becomes `10` (normal).

Event streaming: a single SSE endpoint `GET /api/v1/events` carries every
part 20 event (`queue.updated`, `job.*`, `stage.*`, `progress.updated`,
…) as named SSE events with JSON data. The Electron main process holds the
one SSE connection and fans events out to renderers over IPC; renderers
never connect to the stream directly.

---

## Alternatives Considered

Integer enums for status/stage — rejected: strings are self-describing in
the database and part 19 typed both columns as strings.

Per-topic SSE endpoints (`/queue/events`, `/jobs/{id}/events`) — rejected:
one desktop client consumes everything; a single stream is simpler and the
main process already fans out.

Storing `resumed` as a status — rejected: it is a transition marker; a
job is never at rest in a "resumed" state.

---

## Consequences

Benefits

Canonical vocabularies shared by backend, IPC contract, and UI

Priority gaps allow later levels without renumbering

One connection to supervise for reconnection/backpressure

Risks

String columns accept any value at the schema level; enforcement lives in
the domain state machine and validators.

---

## Migration Strategy

None — part 19's string/integer columns already fit. The Python-side
priority default changes from 0 to 10 (no schema change; no existing job
rows in any real database).

---

## Related Documents

10 Queue System

19 Database ERD & Schema Specification

20 API & IPC Specification

---

# Future ADR Numbers

Reserve numbers sequentially.

ADR-0009

ADR-0010

...

Never reuse numbers.

---

# Change Policy

When changing an accepted decision:

Do not edit the existing ADR.

Instead:

1. Create a new ADR.

2. Mark the previous ADR as

Superseded

3. Reference the new ADR.

Maintain complete project history.

---

# Review Process

Every architecture decision must answer:

Why is the change needed?

What alternatives were considered?

Why were they rejected?

How will migration occur?

What risks exist?

What documentation requires updating?

---

# AI Coding Agent Instructions

Before changing architecture:

1. Read this document.

2. Check for existing ADRs.

3. If the change conflicts with an accepted ADR:

   * Stop implementation.
   * Explain the conflict.
   * Request approval before continuing.

4. Never silently replace an accepted architecture.

---

# Architecture Governance

Architecture changes require:

* Updated ADR
* Updated Engineering Handbook
* Updated Implementation Specification
* Updated ROADMAP
* Migration plan
* Test plan

---

# Final Rule

Architecture decisions are permanent historical records.

Never rewrite history.

Always create a new ADR when architecture changes.
