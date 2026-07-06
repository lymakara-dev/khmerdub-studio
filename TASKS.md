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

**Phase 5 — Project Management**

Status

🟡 In Progress

---

# Sprint Goal

Deliver end-to-end project management per IMPLEMENTATION_SPEC.md ("Project
Management": Create, Open, Save, Delete, Recent Projects) on the Phase 4
persistence layer: application-layer use cases (part 05), the part 20
`/projects` REST endpoints, the reserved `project:*` IPC commands, and the
frontend project library UI (parts 06/13/21).

Definition of Done (per IMPLEMENTATION_SPEC.md: "Projects persist
correctly.")

* `/api/v1/projects` implements GET (list), POST, GET/{id}, PATCH/{id},
  DELETE/{id} per part 20, using part 20 envelopes and error registry
  codes, backed by the Phase 4 repositories through application-layer use
  cases (no repository access from route handlers).
* Projects can be created, opened, renamed, deleted, and listed as recent
  from the UI running in Electron; deleting a project follows the
  repository delete-ordering path and never orphans rows.
* `project:*` IPC commands (part 20: create/open/save/close) are typed,
  sender-validated, and covered by contract tests.
* Frontend service layer validates responses with Zod; project state lives
  in the store per part 06.
* Both quality gates green: backend `ruff` + `mypy --strict` + `pytest`;
  frontend `npm test` + `tsc -b` + Vite/Electron builds + oxlint. Live
  check in Electron passes.

---

# Work Packages

Work is split into packages assigned to sub-agents. Packages must respect
the folder structure in handbook parts 03/05/06 and the API/IPC contract in
part 20.

## WP-1 — Backend Project API

* [x] Application-layer use cases (part 05: `app/application/`) for create,
  get, list, update, delete project — orchestrating Phase 4 repositories
  via `session_scope`; no business logic in route handlers
* [x] `/api/v1/projects` routes per part 20 (list, create, get, patch,
  delete) with part 20 envelopes, error codes, and request validation
* [x] Recent projects: decide and record how "recent" is tracked (needs a
  lead ruling + possibly migration `0003` and an ADR if a column is added)
* [x] Delete uses the repository subtree-delete path; RESTRICT semantics
  respected (no orphaned rows — verify with the Phase 4 integrity helpers
  in tests)
* [x] Integration tests for every endpoint including error paths

## WP-2 — Project IPC & Shell Integration (depends on WP-1)

* [x] `project:*` IPC commands per part 20 (create/open/save/close) —
  typed contract entries, preload methods, sender-validated handlers;
  semantics ruled by the lead before implementation (DB-backed projects;
  Phase 3 ruling deferred the project-file format question to this phase)
* [x] Dialog integration: Open Project flows through the Phase 3
  `dialog:*` pickers where a path is required (per ADR-0007, opening is
  selecting a DB record — no path is required; the create flow's root
  directory picker is WP-3 UI work using the existing dialog channels)
* [x] IPC contract tests extended to the new channels

## WP-3 — Frontend Project Library (depends on WP-1; parallel with WP-2)

* [x] Project service + Zod schemas for the part 20 project envelope
* [x] Project state in the Zustand store / TanStack Query per part 06
* [x] Project library UI (parts 13/21): create, open, rename, delete,
  recent projects list
* [x] Unit tests for service and state; component tests for the library
  page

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
  Project Management — which is ROADMAP v2.0's Phase 5, the current phase).
  `ROADMAP.md` v2.0 and this file govern phase order.
* Open design questions carried into Phase 5, to be ruled by the lead
  during WP planning/review:
  * Project file format: Phase 3 deferred the Open/Save Project file
    extension question to this phase. The database is the authoritative
    store (part 19); whether "Open/Save Project" means DB records only or
    an on-disk project file needs an explicit ruling (and an ADR if a file
    format is introduced).
  * Recent projects tracking: part 19's `projects` table has no
    last-opened column; adding one requires migration `0003`.
  * `project:save` / `project:close` semantics with a DB-authoritative
    store.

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

Do not store permanent documentation here.

---

# Next Phase

**Phase 6 — Queue Engine** (per `ROADMAP.md` v2.0)

Do not begin this phase until Phase 5 is complete.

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
