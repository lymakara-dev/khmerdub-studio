# Phase 21 Design: Testing & Quality Assurance

Date: 2026-07-13
Status: Approved (brainstorming), pending implementation plan

## Context

ROADMAP.md's Phase 21 is "Testing & Quality Assurance," the first phase
since Phase 6 that doesn't add or replace a pipeline stage — the 9-stage
pipeline (ADR-0008) is fully real as of Phase 18 (Export), and Phase 20
closed out performance work. ROADMAP.md leaves Phase 21's deliverables to
be "defined in TASKS.md when the phase is planned"; this spec is that
planning step.

IMPLEMENTATION_SPEC.md's pre-insertion "Phase 17 — Testing" entry lists:
Unit tests / Integration tests / End-to-end tests / Benchmark tests, DoD
"All tests pass." The engineering handbook's `docs/engineering/14-testing-
strategy.md` describes a much larger aspirational scope: the full testing
pyramid, AI validation, media validation, performance/stress/recovery/
security/compatibility testing, a curated benchmark dataset, CI, and
per-layer code coverage targets (Domain 90% / Application 85% /
Infrastructure 75% / UI 70%).

Reality check performed before scoping:

* 581 backend / 977 frontend tests already exist, built up incrementally
  as each of the 20 prior phases added its own unit + integration tests.
  A full end-to-end pipeline integration test already exists
  (`backend/tests/integration/test_scheduler.py::
  test_full_pipeline_run_persists_every_stage_and_completes`), exercising
  all 9 stages against fakes/doubles.
* There is **no CI configuration anywhere** (no `.github/workflows/`),
  despite a `git remote` (`github.com/lymakara-dev/khmerdub-studio`) now
  existing — earlier project memory recorded "no remote," which is now
  stale.
* `pytest-cov` is an installed dev dependency but not wired to any
  coverage report or threshold.
* No frontend E2E tooling exists (Vitest only; no Playwright/Cypress).
* `docs/benchmarks/` is an empty scaffolded directory with no curated
  test-media fixtures or AI-quality benchmark process.
* Meaningful recovery/security ground is **already** covered by existing
  tests: `test_path_validation.py`, `test_retry_policy.py`,
  `test_settings_registry.py`, and queue-recovery assertions inside
  `test_scheduler.py` / `test_queue_api.py`. The handbook's aspirational
  list is not a blank slate.

Given the handbook's full scope is far larger than one phase should
attempt (curated media benchmarking is an ongoing practice, not a
one-time deliverable; full frontend E2E is a standing tooling investment
with real maintenance cost), this phase scopes deliberately: automatable,
code-level hardening now; media-benchmarking and full frontend E2E are
named explicitly as deferred, not silently dropped.

## Decision: scope — five in/out calls

Confirmed with the user one at a time before design:

1. **CI: in scope.** Stand up GitHub Actions now that a remote exists,
   mirroring the existing local quality gates. Even in a solo,
   direct-to-main workflow, CI catches regressions the local gate would
   otherwise only catch on the next manual run.
2. **Frontend E2E (Playwright against real Electron): deferred.** The
   existing backend full-pipeline integration test plus the established
   per-phase-closure CDP live-check technique already cover this at
   reasonable cost. Revisit only if a UI regression actually slips
   through that these would have caught.
3. **Coverage: measure AND enforce** the handbook's four layer
   thresholds as CI-failing gates, not just reported. With 581/977
   existing tests, coverage is likely already close to target — this
   turns an aspirational number into a real backstop.
4. **Curated benchmark dataset + human-graded AI validation: deferred.**
   Open-ended ongoing investment requiring real curated media this
   project doesn't have. Better suited to its own future initiative or
   folded into Phase 25 (Release Candidate)'s manual QA pass than forced
   into this phase's checklist.
5. **Stress/recovery/security: targeted scenario tests, not generic
   stress.** Add tests for the specific gaps the handbook names that
   aren't covered yet (process-restart recovery, low-disk-space,
   provider outages). Skip generic volume stress ("100 queued videos")
   as low-value busywork for a single-user desktop app.

## Decision: work-package structure — infra first, then scenarios

Three work packages, in dependency order (chosen over "scenarios first"
or "one combined WP" so CI is live and catching regressions in real time
while WP-2's new tests are being written, rather than being configured
only after the fact):

### WP-1 — CI + coverage enforcement

New `.github/workflows/ci.yml`, triggered on push to `main` and on
`pull_request`. Two jobs, each mirroring the existing local quality gate
exactly (same commands, not a parallel/divergent CI-only recipe):

* **backend**: `uv sync` → `ruff check .` → `mypy` (bare invocation —
  the canonical `backend.app`-only scope, per established project
  convention; `mypy backend` as an explicit arg is NOT used, since it
  pulls in the pre-existing test-file `response.json()` untyped-return
  idiom outside the canonical gate) → `pytest -q --cov=backend/app
  --cov-report=term-missing` → build check.
* **frontend**: `npm ci` → `tsc -b` → `oxlint` → `npm test` (adding
  `@vitest/coverage-v8` as a new devDependency, not currently installed)
  → `npm run build` → `npm run build:electron`.

Per-layer coverage enforcement:

* **Backend**: coverage.py's `fail_under` is not natively per-directory,
  so a small `scripts/check_coverage.py` reads the coverage data by
  module prefix and checks three buckets against `backend/app/`'s real
  directory layout: `domain/` ≥ 90%, `application/` ≥ 85%, and
  `infrastructure/` + `providers/` + `workers/` + `api/` + `config/`
  (folded together) ≥ 75% — the handbook names exactly four layers, and
  everything outside `domain/`/`application/`/the UI is an adapter or
  entry point, not core logic, so it belongs in the infrastructure
  bucket rather than inventing new layer names.
* **Frontend**: UI ≥ 70% via `vitest.config.ts`'s built-in
  `coverage.thresholds`, since Vitest supports this natively — no
  separate script needed.

### WP-2 — Scenario test suites

Three new backend-only integration test modules, each targeting a
handbook-named gap not covered by existing tests. All exercise real
scheduler/worker code with fakes only at the provider/filesystem
boundary — consistent with how every prior phase's tests are built, not
a new testing style:

* `test_process_restart_recovery.py` — persist a queued/in-progress job,
  simulate a process restart (a fresh scheduler instance against the
  same DB), assert the job resumes/recovers correctly rather than
  getting stuck or double-processed. This is real recovery behavior,
  distinct from the existing retry-policy unit tests (which cover
  in-process retry, not restart-across-process-boundary recovery).
* `test_low_disk_space.py` — Phase 20's `StdlibResourceManager` (`backend/
  app/application/queue/resource_manager.py`) already gates render
  capacity on real `shutil.disk_usage` free-space checks
  (`check_render_capacity`/`_check_disk`); this test is pure test-writing,
  not new production code. Drive it end-to-end through the real scheduler
  with a fake/low-threshold resource manager and assert a job correctly
  waits/degrades rather than being scheduled, and that job/queue state
  lands in a sane terminal state.
* `test_provider_outage_recovery.py` — a fake provider that fails N
  times then recovers (or fails permanently), asserting the existing
  retry policy and per-segment graceful-degrade postures (established in
  Phases 12/13/15) actually engage end-to-end through the real
  scheduler, not just at the unit level the existing provider tests
  already cover.

### WP-3 — Coverage remediation, manual QA doc, closure

* Run WP-1's coverage report against the full suite (existing tests +
  WP-2's additions). Backfill targeted tests for any layer that misses
  its threshold — but this is capped: a miss becomes a Low Priority
  TASKS.md follow-up rather than blocking phase closure, so an untuned
  target can't hold the whole phase hostage.
* Add a manual QA checklist doc (`docs/engineering/testing/manual-qa-
  checklist.md`), converting handbook Part 14's "Manual Testing" and
  "Release Checklist" prose sections into an actual reusable checklist
  (UI responsiveness, accessibility, keyboard shortcuts, timeline
  editing, settings, export wizard, smoke test). Cheap, no tooling
  dependency, and genuinely missing today.
* Standard phase closure: ADR-0021 finalized, ROADMAP.md milestone
  flipped, TASKS.md rewritten for Phase 22.

## Definition of Done

* CI green on `main`: lint + mypy + pytest + coverage (backend), tsc +
  oxlint + vitest + coverage + build (frontend).
* Coverage thresholds enforced in CI — met, or any gap explicitly
  tracked as a Low Priority follow-up, never silently ignored.
* All three WP-2 scenario test suites passing.
* Manual QA checklist document exists.
* All pre-existing 581+/977+ tests still pass; no regressions.

## Explicitly out of scope (deferred, not dropped)

* Frontend E2E via Playwright/real Electron automation.
* Curated benchmark media dataset + human-graded AI output quality
  scoring.
* Generic volume/load stress testing (e.g. "100 queued videos").
