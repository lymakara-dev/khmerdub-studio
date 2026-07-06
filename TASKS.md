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

**Phase 4 — Database & Persistence**

Status

🟡 In Progress

---

# Sprint Goal

Implement the full application schema and persistence layer defined by
handbook parts 11 (Database Design) and 19 (ERD & Schema Specification):
SQLAlchemy ORM models for every specified table, reversible Alembic
migrations on top of the Phase 1 baseline, domain repository interfaces with
SQLite implementations per part 05 (Repository Pattern), and migration-time
safety (automatic pre-migration backup, integrity checks).

Definition of Done

* Every table in part 19 exists as an ORM model with the specified naming
  rules (plural snake_case tables, UUID primary keys, `created_at` /
  `updated_at` timestamps), constraints, and indexes.
* One reversible Alembic migration chain on top of `20260703_0001`;
  upgrade and downgrade both tested.
* Domain repository interfaces (no SQLAlchemy imports in `domain/`) with
  SQLite implementations in `infrastructure/database/` for every aggregate;
  transactions per parts 11/19 (queue updates, checkpoint writes, bulk
  imports commit atomically).
* Automatic pre-migration backup via the SQLite backup API (part 19,
  Backup); integrity check helpers (foreign-key check, orphan detection).
* Tests verify constraints, foreign keys, cascade rules, and migration
  integrity (part 11, Testing).
* Quality gate: `ruff` clean, `mypy --strict` clean, `pytest` green.

---

# Work Packages

Work is split into packages assigned to sub-agents. Packages must respect
the folder structure in handbook parts 03/05 and the schema in parts 11/19.
Where parts 11 and 19 disagree, part 19 (implementation reference) governs —
report any conflict encountered, do not resolve silently.

## WP-1 — Schema & Migrations

* [x] ORM models for all part 19 tables: projects, videos, jobs,
  stage_checkpoints, transcripts, transcript_segments, speakers,
  translations, voice_assignments, tts_outputs, render_jobs, assets,
  settings, cache_entries, logs
* [x] Naming rules per part 19: plural snake_case tables, UUID primary keys,
  `<table>_id` foreign keys, `created_at`/`updated_at` timestamps
* [x] Constraints per part 19: FKs enforced, restrict deletes on active
  jobs, unique `project_id + checksum` on videos, unique
  `transcript_id + label` on speakers
* [x] Indexes per parts 11/19 index strategy (justified, no large text
  columns)
* [x] Reversible Alembic migration(s); upgrade + downgrade tested
* [x] Migration integrity test joins the suite

## WP-2 — Repository Layer (depends on WP-1)

* [x] Domain repository interfaces in `app/domain/repositories/` (pure
  Python; no FastAPI/SQLAlchemy imports per part 05)
* [x] SQLite implementations in `app/infrastructure/database/` using
  SQLAlchemy; parameterized queries only
* [x] Session/transaction handling: atomic commits for queue updates,
  checkpoint writes, and bulk imports (parts 11/19, Transactions)
* [x] Lazy relationship loading; no N+1 patterns in list operations
* [x] Integration tests: constraints, foreign keys, cascade rules exercised
  through the repositories

## WP-3 — Migration Safety & Integrity (depends on WP-1; parallel with WP-2)

* [x] Automatic pre-migration backup using the SQLite backup API before
  `upgrade` runs (part 19, Backup)
* [x] Integrity check helpers: foreign-key check, orphan detection, expired
  cache cleanup (part 19, Integrity Checks; retention rules per part 11 —
  purge only expired cache, never user data)
* [x] Tests for backup creation and integrity checks

---

# Low Priority

* [ ] Improve developer documentation (carried from Phase 1)
* [ ] Optimize startup time (carried from Phase 1)
* [ ] Harden dev-mode startup: `loadURL` rejection when the Vite dev server
  is down escapes `runApplication` as an unhandled rejection (shell still
  quits cleanly; reported by Phase 3 WP-2)

---

# Blocked

None

---

# Risks

* `IMPLEMENTATION_SPEC.md` uses an older phase numbering (its "Phase 2" is
  Project Management). `ROADMAP.md` v2.0 and this file govern phase order:
  the current phase is Phase 4 — Database & Persistence.
* Handbook parts 11 and 19 disagree on details (e.g. part 11 `renders` vs
  part 19 `render_jobs`; part 11 hangs `transcripts` off `jobs`, part 19's
  ERD hangs them off `videos`). Ruling: part 19 is the implementation
  reference and governs; conflicts are reported in sprint notes as they are
  found.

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

Do not store permanent documentation here.

---

# Next Phase

**Phase 5 — Project Management** (per `ROADMAP.md` v2.0)

Do not begin this phase until Phase 4 is complete.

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
