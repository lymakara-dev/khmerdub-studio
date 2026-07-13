# Phase 21 — Testing & Quality Assurance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up GitHub Actions CI with enforced per-layer coverage thresholds, add three targeted scenario test suites for recovery/low-disk/provider-outage gaps that exist in production code today but have zero test coverage, and close the phase with a manual QA checklist doc.

**Architecture:** No production behavior changes except where WP-2 discovers and must work around real gaps in already-existing code (`run_startup_recovery`, `StdlibResourceManager`, `RetryPolicy`) — this phase is pure test/tooling investment. WP-1 lands local + CI tooling first (coverage config, `scripts/check_coverage.py`, `.github/workflows/ci.yml`) so CI is live and catching regressions before WP-2's new tests are written. WP-2 adds three new backend integration test modules following this codebase's established per-file-local-helpers pattern (every existing `backend/tests/integration/*.py` file defines its own `_seed_video`/`_make_scheduler`-style helpers rather than sharing a module — confirmed by grep, not assumed). WP-3 closes the phase.

**Tech Stack:** pytest + pytest-cov + coverage.py (backend), Vitest + `@vitest/coverage-v8` (frontend), GitHub Actions (`astral-sh/setup-uv`, `actions/setup-node`).

## Global Constraints

* Backend quality gate (every task): `uv run --extra dev python -m ruff check .` + `python -m mypy` (bare invocation — the canonical `backend.app`-only scope; never `mypy backend` as an explicit arg, which pulls in ~18 pre-existing test-file-only errors outside the canonical gate) + `python -m pytest -q`.
* Frontend quality gate (every task touching `frontend/`): `npm test` + `tsc -b` + `npm run build` + `npm run build:electron` + `npm run lint` (oxlint; the pre-existing `button.tsx` warning is expected and OK).
* No new mypy errors beyond the existing tracked baseline. No new oxlint warnings beyond the existing `button.tsx` one.
* Coverage thresholds (ADR-0021, handbook part 14): `backend/app/domain/` ≥ 90%, `backend/app/application/` ≥ 85%, `backend/app/infrastructure/` + `backend/app/providers/` + `backend/app/workers/` + `backend/app/api/` + `backend/app/config/` (one folded "infrastructure" bucket) ≥ 75%, frontend `src/**` (renderer/UI) ≥ 70%.
* New scenario tests (WP-2) exercise real scheduler/worker/recovery code with fakes only at the provider/filesystem/clock boundary — this project's established testing style (every prior phase's tests do this), not a new one.
* Every new WP-2 test file is self-contained: define its own local `_seed_video`/`_make_scheduler`-style helpers rather than importing from `test_scheduler.py` or extracting a shared module — this matches the existing repeated pattern across `backend/tests/integration/*.py` (confirmed: `test_queue_api.py`, `test_render_jobs_api.py`, `test_system.py`, etc. each define their own copies rather than sharing one).
* Sub-agents never commit, never edit `TASKS.md`/`ROADMAP.md`/`ARCHITECTURE_DECISIONS.md`. The lead reviews each work package's diff file-by-file, independently reruns the full quality gate in the worktree, commits, fast-forward-merges to `main`, updates `TASKS.md`, then dispatches the next work package.

---

## File Structure

```
pyproject.toml                                          [modify] pytest-cov wiring, [tool.coverage] config
scripts/
  __init__.py                                            [create] empty, makes scripts/ an importable package
  check_coverage.py                                       [create] per-layer coverage gate (WP-1)
backend/tests/unit/
  test_check_coverage_script.py                           [create] tests for the gate script (WP-1)
backend/tests/integration/
  test_process_restart_recovery.py                        [create] drives real run_startup_recovery() (WP-2)
  test_low_disk_space.py                                  [create] drives real StdlibResourceManager gating (WP-2)
  test_provider_outage_recovery.py                        [create] drives real RetryPolicy end-to-end (WP-2)
frontend/
  package.json                                            [modify] add @vitest/coverage-v8 devDependency
  vitest.config.ts                                        [modify] add root-level coverage config + thresholds
.github/workflows/
  ci.yml                                                   [create] backend + frontend jobs (WP-1)
docs/engineering/testing/
  manual-qa-checklist.md                                   [create] handbook part 14's Manual Testing/Release Checklist, made concrete (WP-3)
```

---

## Task 1: Backend coverage config wiring

**Files:**
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: a `coverage json` command that writes `coverage.json` at the repo root, readable by Task 2's `scripts/check_coverage.py`.

- [ ] **Step 1: Add `[tool.coverage.run]` and `[tool.coverage.report]` sections**

Add to `pyproject.toml`, after the existing `[tool.pytest.ini_options]` block:

```toml
[tool.coverage.run]
source = ["backend/app"]
omit = ["backend/app/__init__.py"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "if TYPE_CHECKING:",
    "raise NotImplementedError",
]
```

- [ ] **Step 2: Verify coverage collection works end to end**

Run:

```bash
uv run --extra dev python -m pytest -q --cov=backend/app --cov-report=term-missing --cov-report=json
```

Expected: the existing 581+ backend tests still pass, a coverage summary table prints per-file, and a `coverage.json` file is created at the repo root. Confirm with:

```bash
python3 -c "import json; data = json.load(open('coverage.json')); print(data['totals'])"
```

Expected: prints a dict containing `num_statements`, `covered_lines`, `percent_covered`, etc. — proves the JSON report shape Task 2 depends on.

- [ ] **Step 3: Remove the generated report artifacts from the working tree**

```bash
rm -f coverage.json .coverage
```

(These are build artifacts, not source — Task 4 below adds `.gitignore` entries so they never get committed.)

- [ ] **Step 4: Add coverage artifacts to `.gitignore`**

Add to `.gitignore` (near the existing `.coverage`/`.pytest_cache/` lines):

```gitignore
coverage.json
htmlcov/
```

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml .gitignore
git commit -m "test: wire pytest-cov JSON reporting for backend coverage gate"
```

---

## Task 2: `scripts/check_coverage.py` per-layer coverage gate

**Files:**
- Create: `scripts/__init__.py`
- Create: `scripts/check_coverage.py`
- Test: `backend/tests/unit/test_check_coverage_script.py`

**Interfaces:**
- Consumes: a `coverage.json` file in the shape Task 1 verified (`{"files": {"<path>": {"summary": {"covered_lines": int, "num_statements": int}}}, ...}`).
- Produces: `evaluate_buckets(coverage_json_path: Path) -> list[BucketResult]` and `main(argv: list[str] | None = None) -> int`, both importable as `from scripts.check_coverage import evaluate_buckets, main, BucketResult`. `main` returns `0` when every bucket meets its threshold, `1` otherwise, and this is what Task 3's CI workflow invokes as `python scripts/check_coverage.py coverage.json`.

- [ ] **Step 1: Create the empty package marker**

```bash
touch scripts/__init__.py
```

- [ ] **Step 2: Write the failing tests**

Create `backend/tests/unit/test_check_coverage_script.py`:

```python
"""Tests for the backend per-layer coverage gate (ADR-0021)."""

import json
from pathlib import Path

import pytest

from scripts.check_coverage import BucketResult, evaluate_buckets, main


def _write_coverage_json(
    tmp_path: Path, files: dict[str, tuple[int, int]]
) -> Path:
    """Write a minimal coverage.py JSON report.

    ``files`` maps a file path to ``(covered_lines, num_statements)``.
    """
    payload = {
        "files": {
            path: {
                "summary": {
                    "covered_lines": covered,
                    "num_statements": total,
                }
            }
            for path, (covered, total) in files.items()
        }
    }
    coverage_path = tmp_path / "coverage.json"
    coverage_path.write_text(json.dumps(payload))
    return coverage_path


def test_evaluate_buckets_sums_per_layer_and_flags_failure(
    tmp_path: Path,
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (90, 100),
            "backend/app/application/queue/scheduler.py": (80, 100),
            "backend/app/infrastructure/database/session.py": (70, 100),
            "backend/app/providers/translation.py": (70, 100),
        },
    )

    results = {result.name: result for result in evaluate_buckets(coverage_path)}

    assert results["domain"].percent == 90.0
    assert results["domain"].ok is True
    assert results["application"].percent == 80.0
    assert results["application"].ok is False
    assert results["infrastructure"].covered_lines == 140
    assert results["infrastructure"].total_lines == 200
    assert results["infrastructure"].percent == 70.0
    assert results["infrastructure"].ok is False


def test_evaluate_buckets_ignores_files_outside_the_three_layers(
    tmp_path: Path,
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (100, 100),
            "backend/app/main.py": (0, 50),
        },
    )

    results = {result.name: result for result in evaluate_buckets(coverage_path)}

    assert results["domain"].percent == 100.0
    assert results["application"].total_lines == 0
    assert results["application"].percent == 100.0
    assert results["application"].ok is True


def test_bucket_result_percent_is_100_when_a_layer_has_no_statements() -> None:
    result = BucketResult(
        name="application", covered_lines=0, total_lines=0, threshold=85.0
    )

    assert result.percent == 100.0
    assert result.ok is True


def test_main_returns_nonzero_and_prints_fail_when_a_layer_misses_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path, {"backend/app/domain/entities/job.py": (50, 100)}
    )

    exit_code = main([str(coverage_path)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "FAIL domain" in captured.out


def test_main_returns_zero_when_every_bucket_meets_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (95, 100),
            "backend/app/application/queue/scheduler.py": (90, 100),
            "backend/app/workers/tts_worker.py": (80, 100),
        },
    )

    exit_code = main([str(coverage_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "OK domain" in captured.out
    assert "OK application" in captured.out
    assert "OK infrastructure" in captured.out
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `uv run --extra dev python -m pytest backend/tests/unit/test_check_coverage_script.py -v`
Expected: `ModuleNotFoundError: No module named 'scripts.check_coverage'` (or all collection errors) — `scripts/check_coverage.py` does not exist yet.

- [ ] **Step 4: Write the implementation**

Create `scripts/check_coverage.py`:

```python
"""Backend per-layer coverage gate (ADR-0021).

Reads a ``coverage json`` report (Task 1's ``pyproject.toml`` wiring
scopes it to ``backend/app``) and enforces the three per-layer
thresholds handbook part 14 names: domain >= 90%, application >= 85%,
and every other ``backend/app`` subpackage (adapters/entry points, not
core logic — providers, workers, api, config, infrastructure itself)
folded into one infrastructure bucket >= 75%. Invoked by
``.github/workflows/ci.yml`` (Task 3) as
``python scripts/check_coverage.py coverage.json``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

_THRESHOLDS: dict[str, float] = {
    "domain": 90.0,
    "application": 85.0,
    "infrastructure": 75.0,
}

_INFRASTRUCTURE_PREFIXES: tuple[str, ...] = (
    "backend/app/infrastructure/",
    "backend/app/providers/",
    "backend/app/workers/",
    "backend/app/api/",
    "backend/app/config/",
)


@dataclass(frozen=True, slots=True)
class BucketResult:
    """One layer's summed coverage against its threshold."""

    name: str
    covered_lines: int
    total_lines: int
    threshold: float

    @property
    def percent(self) -> float:
        """Return covered-line percentage; a layer with no statements is 100%."""
        if self.total_lines == 0:
            return 100.0
        return (self.covered_lines / self.total_lines) * 100.0

    @property
    def ok(self) -> bool:
        """Return whether this layer meets its threshold."""
        return self.percent >= self.threshold


def _bucket_for(file_path: str) -> str | None:
    """Return which coverage bucket a ``backend/app``-relative path belongs to."""
    if file_path.startswith("backend/app/domain/"):
        return "domain"
    if file_path.startswith("backend/app/application/"):
        return "application"
    if any(file_path.startswith(prefix) for prefix in _INFRASTRUCTURE_PREFIXES):
        return "infrastructure"
    return None


def evaluate_buckets(coverage_json_path: Path) -> list[BucketResult]:
    """Sum a coverage.py JSON report's files into the three layer buckets."""
    data = json.loads(coverage_json_path.read_text())
    totals: dict[str, tuple[int, int]] = {name: (0, 0) for name in _THRESHOLDS}
    for file_path, file_data in data["files"].items():
        bucket = _bucket_for(file_path.replace("\\", "/"))
        if bucket is None:
            continue
        summary = file_data["summary"]
        covered, total = totals[bucket]
        totals[bucket] = (
            covered + summary["covered_lines"],
            total + summary["num_statements"],
        )
    return [
        BucketResult(
            name=name,
            covered_lines=covered,
            total_lines=total,
            threshold=_THRESHOLDS[name],
        )
        for name, (covered, total) in totals.items()
    ]


def main(argv: list[str] | None = None) -> int:
    """Print each bucket's result; return 1 if any bucket misses its threshold."""
    args = argv if argv is not None else sys.argv[1:]
    coverage_json_path = Path(args[0] if args else "coverage.json")
    results = evaluate_buckets(coverage_json_path)
    failed = False
    for result in results:
        status = "OK" if result.ok else "FAIL"
        print(
            f"{status} {result.name}: {result.percent:.1f}% "
            f"(threshold {result.threshold:.0f}%, "
            f"{result.covered_lines}/{result.total_lines} lines)"
        )
        if not result.ok:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run --extra dev python -m pytest backend/tests/unit/test_check_coverage_script.py -v`
Expected: all 5 tests PASS.

- [ ] **Step 6: Run the full backend quality gate**

Run:

```bash
uv run --extra dev python -m ruff check .
uv run --extra dev python -m mypy scripts
uv run --extra dev python -m pytest -q
```

Expected: `ruff check .` clean (note: `scripts/` is outside the canonical bare-`mypy` gate — `[tool.mypy] packages = ["backend.app"]` — so `mypy scripts` is run explicitly here as a one-off check for this new file only, not part of the ongoing canonical gate); all backend tests pass.

- [ ] **Step 7: Commit**

```bash
git add scripts/__init__.py scripts/check_coverage.py backend/tests/unit/test_check_coverage_script.py
git commit -m "test: add per-layer backend coverage gate script"
```

---

## Task 3: Frontend coverage with `@vitest/coverage-v8`

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/vitest.config.ts`

**Interfaces:**
- Produces: `npm test -- --coverage` (and CI's equivalent) enforcing `src/**` line/function/branch/statement coverage ≥ 70%, failing the command's exit code when unmet — no new exported functions, this is configuration only.

- [ ] **Step 1: Install the coverage provider**

```bash
cd frontend && npm install --save-dev @vitest/coverage-v8@^4.1.9
```

(Pinned to match the existing `vitest@^4.1.9` major version in `frontend/package.json` — a mismatched major version between `vitest` and `@vitest/coverage-v8` is a common, confusing failure mode worth avoiding explicitly.)

- [ ] **Step 2: Add the coverage config**

Edit `frontend/vitest.config.ts` — add a root-level `coverage` key alongside the existing `projects` array (coverage is a cross-project concern in Vitest's workspace/projects mode, configured once, not per-project):

```ts
export default defineConfig({
  test: {
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/**/*.test.{ts,tsx}",
        "src/main.tsx",
        "src/vite-env.d.ts",
      ],
      thresholds: {
        lines: 70,
        functions: 70,
        branches: 70,
        statements: 70,
      },
    },
    projects: [
      {
        resolve: {
          alias: {
            "@": fileURLToPath(new URL("./src", import.meta.url)),
          },
        },
        test: {
          name: "renderer",
          environment: "jsdom",
          include: ["src/**/*.test.{ts,tsx}"],
        },
      },
      {
        test: {
          name: "electron-main",
          environment: "node",
          include: ["electron/**/*.test.ts"],
          exclude: ["electron/dist/**"],
        },
      },
    ],
  },
});
```

`electron/**` stays untested-for-coverage-threshold deliberately: handbook part 14's "UI: 70%" names the renderer layer (`src/`), and Electron main-process/preload code is bridge/infrastructure code with no handbook-named bucket of its own — scoping `include` to `src/**` keeps the 70% number meaningful rather than diluted by an unrelated layer. `electron/**` tests still run in CI (Task 5); they're just not coverage-gated.

- [ ] **Step 3: Verify coverage collection and enforcement work**

Run: `cd frontend && npx vitest run --coverage`
Expected: the existing 977+ frontend tests still pass, a coverage summary table prints, and the command exits non-zero ONLY if `src/**`'s actual coverage is below 70% on any of the four metrics — since 20 phases' worth of component/hook tests already exist, expect this to likely pass outright; if it fails, note the exact failing metric/percentage in the work-package report for WP-3 to address (do not silently lower the threshold to make it pass).

- [ ] **Step 4: Add `test:coverage` npm script**

Edit `frontend/package.json`'s `"scripts"` block, adding one entry (leave every existing script untouched):

```json
    "test": "vitest run",
    "test:coverage": "vitest run --coverage",
```

- [ ] **Step 5: Run the full frontend quality gate**

```bash
cd frontend && npm test && npx tsc -b && npm run build && npm run build:electron && npm run lint
```

Expected: all green, same as before this task — this task adds a new script and config, it does not change any source file the existing gate commands check.

- [ ] **Step 6: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/vitest.config.ts
git commit -m "test: add frontend coverage thresholds via @vitest/coverage-v8"
```

(`package-lock.json` is gitignored per this repo's `.gitignore` — `git add` will simply report it as ignored/no-op if so; if a `package-lock.json` exists locally and IS tracked, include it. Verify with `git check-ignore frontend/package-lock.json` first if unsure.)

---

## Task 4: `.github/workflows/ci.yml`

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: Task 1's `--cov=backend/app --cov-report=json` pytest invocation, Task 2's `scripts/check_coverage.py`, Task 3's `npm run test:coverage`. No new application code interfaces — this task only wires existing, already-verified commands into CI.

- [ ] **Step 1: Write the workflow file**

Create `.github/workflows/ci.yml`:

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v3
        with:
          python-version: "3.13"

      - name: Install dependencies
        run: uv sync --extra dev

      - name: Lint (ruff)
        run: uv run python -m ruff check .

      - name: Type check (mypy)
        run: uv run python -m mypy

      - name: Test with coverage
        run: |
          uv run python -m pytest -q \
            --cov=backend/app \
            --cov-report=term-missing \
            --cov-report=json

      - name: Enforce per-layer coverage thresholds
        run: uv run python scripts/check_coverage.py coverage.json

  frontend:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: frontend
    steps:
      - uses: actions/checkout@v4

      - name: Install Node
        uses: actions/setup-node@v4
        with:
          node-version: "22"
          cache: "npm"
          cache-dependency-path: frontend/package-lock.json

      - name: Install dependencies
        run: npm ci

      - name: Type check
        run: npx tsc -b

      - name: Lint (oxlint)
        run: npm run lint

      - name: Test with coverage
        run: npm run test:coverage

      - name: Build renderer
        run: npm run build

      - name: Build electron main
        run: npm run build:electron
```

- [ ] **Step 2: Verify the workflow file is valid YAML**

Run:

```bash
python3 -c "import yaml, sys; yaml.safe_load(open('.github/workflows/ci.yml')); print('valid YAML')"
```

Expected: prints `valid YAML` with no exception. (If `pyyaml` is not installed in this environment, run `uv run --extra dev python -c "..."` instead — `pyyaml` is a transitive dependency of several already-installed packages; if the import itself fails, install it ad hoc with `uv run --with pyyaml python -c "..."` rather than adding a new project dependency for a one-off syntax check.)

- [ ] **Step 3: Verify every step's command actually succeeds locally**

Run each command from `ci.yml` directly in the repo root / `frontend/` exactly as written (not `uv run --extra dev`, which was this repo's established local-dev habit — CI's `uv sync --extra dev` once at setup makes plain `uv run python -m ...` equivalent for the rest of the job):

```bash
uv sync --extra dev
uv run python -m ruff check .
uv run python -m mypy
uv run python -m pytest -q --cov=backend/app --cov-report=term-missing --cov-report=json
uv run python scripts/check_coverage.py coverage.json
cd frontend && npm ci && npx tsc -b && npm run lint && npm run test:coverage && npm run build && npm run build:electron
```

Expected: every command exits 0. This is the same verification CI will perform; running it locally first catches an environment/command mistake before pushing (e.g. `astral-sh/setup-uv`'s exact `uv run` semantics, a missing `working-directory`, etc.) without spending an actual CI run to discover it.

- [ ] **Step 4: Clean up local artifacts from the dry run**

```bash
rm -f coverage.json .coverage
```

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/ci.yml
git commit -m "ci: add GitHub Actions workflow mirroring the local backend/frontend quality gates"
```

---

## Task 5: `test_process_restart_recovery.py`

**Files:**
- Create: `backend/tests/integration/test_process_restart_recovery.py`

**Interfaces:**
- Consumes: `run_startup_recovery() -> RecoveryReport` from `backend.app.application.queue.recovery` (already implemented, wired into `app.main`'s lifespan, currently has ZERO test coverage anywhere in the suite — confirmed by repo-wide grep before writing this plan). `RecoveryReport` has `interrupted_job_ids: tuple[UUID, ...]`, `resumed_job_ids: tuple[UUID, ...]`, `completed_job_ids: tuple[UUID, ...]`, `checkpoint_corrections: tuple[str, ...]`.
- Produces: nothing new — this task is pure test-writing against existing production code.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/integration/test_process_restart_recovery.py`:

```python
"""Startup recovery (ADR-0021 WP-2): real ``run_startup_recovery()`` coverage.

``backend.app.application.queue.recovery.run_startup_recovery`` is wired
into ``app.main``'s lifespan and runs on every process start, but had zero
test coverage anywhere in the suite before this file (confirmed by a
repo-wide grep before this phase). These tests simulate an unclean
shutdown by writing job/checkpoint rows directly (no live ``Scheduler``
involved — the crash-then-restart scenario is exactly "a job's rows are
however they were left when the process died"), then call the real
recovery function and assert what it does to those rows.
"""

from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.queue.recovery import run_startup_recovery
from backend.app.config import Settings
from backend.app.domain.entities.job import Job, StageCheckpoint
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path):  # noqa: ANN201
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "queue.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield None
    dispose_database()


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id."""
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _seed_interrupted_job(
    video_id: UUID,
    *,
    status: JobStatus,
    stage: Stage,
    completed_stages: tuple[Stage, ...],
) -> UUID:
    """Persist a job stuck in ``status``, with checkpoints for ``completed_stages``.

    Simulates the exact rows a process crash leaves behind: the job row
    still says ``status``/``stage`` (whatever it was at the moment of the
    crash), and every stage that actually finished has a completed
    checkpoint — regardless of what the job row's own ``stage`` column
    says (real crashes can leave these disagreeing, which is exactly what
    ``run_startup_recovery`` reconciles).
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        job = repository.save(
            Job(
                video_id=video_id,
                status=status.value,
                stage=stage.value,
                priority=10,
            )
        )
        for completed_stage in completed_stages:
            repository.save_checkpoint(
                StageCheckpoint(
                    job_id=job.id,
                    stage=completed_stage.value,
                    completed=True,
                    duration_ms=100,
                )
            )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def test_recovery_resumes_a_running_job_at_its_first_incomplete_stage(
    tmp_path: Path,
) -> None:
    """A job crashed mid-pipeline: recovery requeues it at the right stage."""
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.TRANSLATION,
        completed_stages=(
            Stage.VALIDATE,
            Stage.EXTRACT_AUDIO,
            Stage.SPEECH_RECOGNITION,
            Stage.SPEAKER_DETECTION,
        ),
    )

    report = run_startup_recovery()

    assert report.interrupted_job_ids == (job_id,)
    assert report.resumed_job_ids == (job_id,)
    assert report.completed_job_ids == ()
    assert report.checkpoint_corrections == ()

    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.WAITING.value
    assert recovered.stage == Stage.TRANSLATION.value


def test_recovery_marks_a_job_completed_when_every_stage_already_checkpointed(
    tmp_path: Path,
) -> None:
    """All 9 stages checkpointed, but the final status write never landed.

    The crash happened between the last stage's checkpoint and the
    scheduler's own ``_finish_completed`` status write — recovery finishes
    the job directly rather than re-queuing a job with nothing left to do.
    """
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.EXPORT,
        completed_stages=STAGE_ORDER,
    )

    report = run_startup_recovery()

    assert report.resumed_job_ids == ()
    assert report.completed_job_ids == (job_id,)

    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.COMPLETED.value
    assert recovered.stage == Stage.EXPORT.value
    assert recovered.progress == 100.0


def test_recovery_corrects_a_stale_stage_column_against_real_checkpoints(
    tmp_path: Path,
) -> None:
    """The job row's own ``stage`` lagged behind what actually completed.

    The job row still says ``speech_recognition`` (the stage column was
    never advanced past the crash point), but a checkpoint exists for
    ``speaker_detection`` too — a real scenario if the crash landed
    between ``_checkpoint_stage`` writing the checkpoint and the caller
    advancing to the next stage. Recovery trusts the checkpoints, not the
    stale column, and records the disagreement.
    """
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.SPEECH_RECOGNITION,
        completed_stages=(
            Stage.VALIDATE,
            Stage.EXTRACT_AUDIO,
            Stage.SPEECH_RECOGNITION,
            Stage.SPEAKER_DETECTION,
        ),
    )

    report = run_startup_recovery()

    assert len(report.checkpoint_corrections) == 1
    assert str(job_id) in report.checkpoint_corrections[0]
    assert "speech_recognition" in report.checkpoint_corrections[0]
    assert "speaker_detection" in report.checkpoint_corrections[0]

    recovered = _get_job(job_id)
    assert recovered.stage == Stage.TRANSLATION.value


def test_recovery_requeues_a_job_stuck_validating_with_no_checkpoints(
    tmp_path: Path,
) -> None:
    """A job crashed during validation, before any stage checkpoint exists."""
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.VALIDATING,
        stage=Stage.VALIDATE,
        completed_stages=(),
    )

    report = run_startup_recovery()

    assert report.resumed_job_ids == (job_id,)
    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.WAITING.value
    assert recovered.stage == Stage.VALIDATE.value


def test_recovery_leaves_waiting_and_completed_jobs_untouched(
    tmp_path: Path,
) -> None:
    """Recovery only ever touches ``running``/``validating`` jobs (part 10)."""
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        waiting_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.VALIDATE.value,
                priority=10,
            )
        )
        completed_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.COMPLETED.value,
                stage=Stage.EXPORT.value,
                priority=10,
                progress=100.0,
            )
        )

    report = run_startup_recovery()

    assert report.interrupted_job_ids == ()
    assert _get_job(waiting_job.id).status == JobStatus.WAITING.value
    assert _get_job(completed_job.id).status == JobStatus.COMPLETED.value
```

- [ ] **Step 2: Run the tests to verify they fail (or pass unexpectedly)**

Run: `uv run --extra dev python -m pytest backend/tests/integration/test_process_restart_recovery.py -v`
Expected: this exercises only already-implemented production code (`run_startup_recovery`), so these tests are expected to PASS immediately — there is no red step here in the usual TDD sense. Treat any FAILURE as a genuine bug discovery in `backend/app/application/queue/recovery.py`, not a signal to adjust the test: re-read `recovery.py` (already reproduced in full in this plan's research) against the failing assertion, and if production code is actually wrong, fix `recovery.py` directly (report the exact bug found — this is real, valuable phase output, more valuable than the test itself).

- [ ] **Step 3: Run the full backend quality gate**

```bash
uv run --extra dev python -m ruff check .
uv run --extra dev python -m mypy
uv run --extra dev python -m pytest -q
```

Expected: `ruff check .` clean (the `# noqa: ANN201` on the `database` fixture matches this project's existing convention for pytest generator fixtures with an implicit `Generator[None]` return that ruff's ANN rule cannot infer without an explicit import — check `test_scheduler.py`'s own `database` fixture; if it instead uses an explicit `Generator[None]` return-type annotation there, mirror that exact style instead of `noqa`, for consistency); zero new mypy errors; all tests pass including the 5 new ones.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/integration/test_process_restart_recovery.py
git commit -m "test: cover run_startup_recovery() end to end (ADR-0021 WP-2)"
```

---

## Task 6: `test_low_disk_space.py`

**Files:**
- Create: `backend/tests/integration/test_low_disk_space.py`

**Interfaces:**
- Consumes: `Scheduler` (`backend.app.application.queue.scheduler`), `StdlibResourceManager`/`ResourceThresholds` (`backend.app.application.queue.resource_manager`), `RetryPolicy`, `default_stage_registry()` — all already exist. `StdlibResourceManager.check_render_capacity()` gates only the RENDER pipeline slot (`Stage.RENDERING`, `Stage.EXPORT`); the AI slot is never disk-gated (confirmed by reading `scheduler.py`'s `_schedule_ready_jobs` before writing this plan — the `if kind is PipelineKind.RENDER:` block is the only call site).
- Produces: nothing new — pure test-writing against already-real gating logic from Phase 20 (ADR-0020).

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/integration/test_low_disk_space.py`:

```python
"""Low-disk-space scheduling gate (ADR-0021 WP-2).

``StdlibResourceManager.check_render_capacity()`` (ADR-0020) already
gates the render pipeline slot on real ``shutil.disk_usage`` free-space
checks — but nothing in the suite drove this end to end through a real
``Scheduler`` with a job that actually reaches the render slot. These
tests do that: a job seeded directly at ``Stage.RENDERING`` (skipping
the eight upstream no-op-registry stages so the test isolates the
render-slot gate specifically), run against a resource manager whose
threshold the test controls.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.events import Event, EventBus
from backend.app.application.queue.resource_manager import (
    ResourceThresholds,
    StdlibResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.application.queue.scheduler import Scheduler
from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import PipelineKind, Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)
from backend.app.workers import default_stage_registry


@pytest.fixture(autouse=True)
def database(tmp_path: Path):  # noqa: ANN201
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "queue.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield None
    dispose_database()


def _seed_video(tmp_path: Path) -> UUID:
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _make_render_stage_job(video_id: UUID) -> UUID:
    """Persist a job already waiting at the render stage."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.RENDERING.value,
                priority=10,
            )
        )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def _resource_manager(*, min_free_disk_bytes: int) -> StdlibResourceManager:
    return StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=1_000.0,
            min_free_disk_bytes=min_free_disk_bytes,
            min_free_ram_bytes=0,
        ),
        monitored_path=Path("."),
    )


def _make_scheduler(resource_manager: StdlibResourceManager) -> tuple[Scheduler, list[Event]]:
    events: list[Event] = []
    bus = EventBus()
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=default_stage_registry(),
        resource_manager=resource_manager,
        retry_policy=RetryPolicy(max_retries=3),
        ai_concurrency=1,
        render_concurrency=1,
    )
    return scheduler, events


async def _run_scheduler(
    scheduler: Scheduler, body: Callable[[], Awaitable[None]]
) -> None:
    await scheduler.start()
    try:
        await body()
    finally:
        await scheduler.stop()


def test_render_job_stays_waiting_when_disk_space_is_below_threshold(
    tmp_path: Path,
) -> None:
    """An impossible disk threshold means the render slot never admits the job."""
    video_id = _seed_video(tmp_path)
    job_id = _make_render_stage_job(video_id)
    # 1 exabyte free-disk requirement: no real machine satisfies this, so
    # `_check_disk` always reports failure without depending on this test
    # runner's actual free disk space.
    resource_manager = _resource_manager(min_free_disk_bytes=10**18)
    scheduler, _events = _make_scheduler(resource_manager)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            # No terminal signal to await (the job is meant to never
            # start) — a short bounded sleep is the correct tool here,
            # not `_wait_until`, which has nothing true to poll for.
            await asyncio.sleep(0.2)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    stalled = _get_job(job_id)
    assert stalled.status == JobStatus.WAITING.value
    assert job_id not in scheduler.running_job_ids(PipelineKind.RENDER)


def test_render_job_starts_once_disk_space_is_above_threshold(
    tmp_path: Path,
) -> None:
    """Control case: a trivially-satisfiable threshold lets the job proceed."""
    video_id = _seed_video(tmp_path)
    job_id = _make_render_stage_job(video_id)
    resource_manager = _resource_manager(min_free_disk_bytes=0)
    scheduler, events = _make_scheduler(resource_manager)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            deadline = asyncio.get_event_loop().time() + 2.0
            while _get_job(job_id).status == JobStatus.WAITING.value:
                if asyncio.get_event_loop().time() > deadline:
                    raise AssertionError("job never left waiting")
                await asyncio.sleep(0.005)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    started = _get_job(job_id)
    assert started.status != JobStatus.WAITING.value
    event_names = [event.name for event in events]
    assert "job.started" in event_names
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run --extra dev python -m pytest backend/tests/integration/test_low_disk_space.py -v`
Expected: with the import fixed as above, both tests are expected to PASS immediately (this drives already-real ADR-0020 gating code). Treat a FAILURE as a genuine finding: re-check whether `_schedule_ready_jobs`'s render-slot gating (reproduced in this plan's research above) actually behaves as documented; if not, this is a real bug to report, not a test to weaken.

- [ ] **Step 3: Run the full backend quality gate**

```bash
uv run --extra dev python -m ruff check .
uv run --extra dev python -m mypy
uv run --extra dev python -m pytest -q
```

Expected: clean, zero new errors, all tests pass.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/integration/test_low_disk_space.py
git commit -m "test: cover render-slot low-disk-space gating end to end (ADR-0021 WP-2)"
```

---

## Task 7: `test_provider_outage_recovery.py`

**Files:**
- Create: `backend/tests/integration/test_provider_outage_recovery.py`

**Interfaces:**
- Consumes: `Scheduler`, `RetryPolicy`, `StageWorker`/`StageContext`/`StageResult`/`StageOutcome` (`backend.app.workers`), `StageRegistry` — all already exist. `RetryPolicy.decide(retry_count, error_code)` classifies `"PROVIDER_UNAVAILABLE"` as retryable (confirmed in `retry_policy.py`, reproduced in this plan's research above).
- Produces: a new local `_FlakyWorker` test double (this file only, not exported) that fails its first N invocations with a given error code, then succeeds.

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/integration/test_provider_outage_recovery.py`:

```python
"""Provider-outage retry recovery (ADR-0021 WP-2).

Drives the existing ``RetryPolicy`` end to end through a real
``Scheduler``, rather than the policy's own unit tests (which already
cover ``decide()`` in isolation) — this proves an outage that resolves
partway through actually results in the job completing, and an outage
that never resolves actually exhausts retries and lands the job
``failed``, using the scheduler's real requeue path
(``Scheduler._finish_failed`` -> ``_requeue`` -> next ``_run`` loop
pass), not just the policy function's return value.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.events import Event, EventBus
from backend.app.application.queue.resource_manager import (
    ResourceThresholds,
    StdlibResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.application.queue.scheduler import Scheduler
from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)
from backend.app.workers import (
    StageContext,
    StageOutcome,
    StageRegistry,
    StageResult,
    StageWorker,
    default_stage_registry,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path):  # noqa: ANN201
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "queue.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield None
    dispose_database()


def _seed_video(tmp_path: Path) -> UUID:
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _make_waiting_job(video_id: UUID, *, stage: Stage) -> UUID:
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=stage.value,
                priority=10,
            )
        )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def _always_permissive_resource_manager() -> StdlibResourceManager:
    return StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=1_000.0, min_free_disk_bytes=0, min_free_ram_bytes=0
        ),
        monitored_path=Path("."),
    )


class _FlakyWorker(StageWorker):
    """Fails its first ``fail_count`` calls with ``error_code``, then succeeds."""

    def __init__(self, stage: Stage, *, fail_count: int, error_code: str) -> None:
        self.stage = stage
        self._fail_count = fail_count
        self._error_code = error_code
        self.call_count = 0

    async def run(self, context: StageContext) -> StageResult:
        self.call_count += 1
        if self.call_count <= self._fail_count:
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=0,
                error_code=self._error_code,
            )
        return StageResult(outcome=StageOutcome.COMPLETED, duration_ms=0)


def _registry_with(worker: StageWorker) -> StageRegistry:
    """Build a default registry with one stage's worker swapped for ``worker``.

    ``StageRegistry.register(worker)`` takes only the worker and reads its
    ``stage`` attribute itself (confirmed against ``backend/app/workers/
    registry.py`` before writing this test) — it does not take a separate
    stage argument.
    """
    registry = default_stage_registry()
    registry.register(worker)
    return registry


def _make_scheduler(
    registry: StageRegistry, *, max_retries: int
) -> tuple[Scheduler, list[Event]]:
    events: list[Event] = []
    bus = EventBus()
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=registry,
        resource_manager=_always_permissive_resource_manager(),
        retry_policy=RetryPolicy(max_retries),
        ai_concurrency=1,
        render_concurrency=1,
    )
    return scheduler, events


async def _wait_until(predicate: Callable[[], bool], *, timeout: float = 3.0) -> None:
    async def _poll() -> None:
        while not predicate():
            await asyncio.sleep(0.005)

    await asyncio.wait_for(_poll(), timeout=timeout)


async def _run_scheduler(
    scheduler: Scheduler, body: Callable[[], Awaitable[None]]
) -> None:
    await scheduler.start()
    try:
        await body()
    finally:
        await scheduler.stop()


def test_job_completes_after_provider_outage_resolves_within_retry_budget(
    tmp_path: Path,
) -> None:
    """Two outages then a success, with retries to spare, completes the job."""
    video_id = _seed_video(tmp_path)
    job_id = _make_waiting_job(video_id, stage=Stage.TRANSLATION)
    worker = _FlakyWorker(
        Stage.TRANSLATION, fail_count=2, error_code="PROVIDER_UNAVAILABLE"
    )
    registry = _registry_with(worker)
    scheduler, events = _make_scheduler(registry, max_retries=3)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()

            async def _settled() -> bool:
                return _get_job(job_id).status in (
                    JobStatus.COMPLETED.value,
                    JobStatus.FAILED.value,
                )

            # Retries requeue to `waiting`, which does not by itself wake
            # the scheduler again from a test's perspective (the scheduler
            # wakes itself internally on `queue.updated` — verified by
            # reading `_finish_failed`, which calls `self.wake()` via the
            # event publish path is NOT automatic; only `queue.updated` is
            # published, not a `wake()` call). Poll-and-nudge: wake the
            # scheduler once per short interval so a requeued job is
            # picked back up, mirroring how a real caller (e.g. an HTTP
            # request handler publishing `queue.updated`) would.
            async def _poll_and_nudge() -> None:
                while not await _settled():
                    await scheduler.wake()
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(_poll_and_nudge(), timeout=3.0)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job_id)
    assert final.status == JobStatus.COMPLETED.value
    assert worker.call_count == 3

    event_names = [event.name for event in events]
    assert event_names.count("job.failed") == 2
    assert event_names.count("job.completed") == 1


def test_job_fails_permanently_when_provider_outage_exceeds_retry_budget(
    tmp_path: Path,
) -> None:
    """An outage that never resolves exhausts retries and ends the job failed."""
    video_id = _seed_video(tmp_path)
    job_id = _make_waiting_job(video_id, stage=Stage.TRANSLATION)
    worker = _FlakyWorker(
        Stage.TRANSLATION, fail_count=100, error_code="PROVIDER_UNAVAILABLE"
    )
    registry = _registry_with(worker)
    scheduler, events = _make_scheduler(registry, max_retries=2)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()

            async def _settled() -> bool:
                return _get_job(job_id).status == JobStatus.FAILED.value

            async def _poll_and_nudge() -> None:
                while not await _settled():
                    await scheduler.wake()
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(_poll_and_nudge(), timeout=3.0)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job_id)
    assert final.status == JobStatus.FAILED.value
    assert final.retry_count == 2
    # 1 original attempt + 2 retries = 3 calls, then the 3rd failure has
    # retry_count(2) == max_retries(2), so RetryPolicy.decide reports
    # should_retry=False and the job stays failed without a 4th attempt.
    assert worker.call_count == 3

    event_names = [event.name for event in events]
    assert event_names.count("job.failed") == 3
    assert "job.completed" not in event_names
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run --extra dev python -m pytest backend/tests/integration/test_provider_outage_recovery.py -v`
Expected: since this drives already-real `RetryPolicy`/`Scheduler` retry-and-requeue logic, both tests are expected to PASS once the `StageRegistry.register` call is confirmed correct (Step 1's verification). A genuine failure here (assuming the registration API is right) points at either a real scheduler bug or a wrong assumption about `wake()`/`queue.updated` semantics in this plan — re-verify against `scheduler.py`'s `_finish_failed`/`_requeue`/`wake` methods (reproduced in this plan's research above) before altering the test's expected values.

- [ ] **Step 3: Run the full backend quality gate**

```bash
uv run --extra dev python -m ruff check .
uv run --extra dev python -m mypy
uv run --extra dev python -m pytest -q
```

Expected: clean, zero new errors, all tests pass (including WP-2's other two new files).

- [ ] **Step 4: Commit**

```bash
git add backend/tests/integration/test_provider_outage_recovery.py
git commit -m "test: cover provider-outage retry recovery end to end (ADR-0021 WP-2)"
```

---

## Task 8: Coverage remediation pass

**Files:**
- Modify: any backend/frontend source or test file where a genuine, cheap-to-close coverage gap is found (exact files unknown until this task runs — see below).
- Modify (conditionally): `TASKS.md` — ONLY to record an accepted Low Priority gap; this is the one exception to "sub-agents never edit TASKS.md," since ADR-0021 explicitly caps this task's scope this way. If this WP's sub-agent needs to record a Low Priority follow-up, it reports the exact wording to the lead instead of editing the file itself — the lead adds it during closure (Task 10).

**Interfaces:** None new — this task is entirely about closing gaps in already-written code from Tasks 1–7 plus the 581+/977+ pre-existing tests.

- [ ] **Step 1: Generate a fresh coverage report against the full suite**

```bash
uv run --extra dev python -m pytest -q --cov=backend/app --cov-report=term-missing --cov-report=json
uv run --extra dev python scripts/check_coverage.py coverage.json
```

- [ ] **Step 2: For each FAIL bucket, identify the specific uncovered lines**

The `--cov-report=term-missing` output printed in Step 1 lists exact uncovered line ranges per file. For each bucket `check_coverage.py` reports as FAIL, read its lowest-covered file(s) and classify each uncovered block:

- **Genuinely untested behavior** (a real branch/function with no test at all): write a real test for it, following this codebase's existing per-layer test conventions (`backend/tests/unit/` for isolated domain/application logic, `backend/tests/integration/` for anything touching the database or scheduler — mirror whichever existing test file already covers the surrounding code).
- **Defensive/unreachable code** (e.g. a `TYPE_CHECKING` branch, an `assert`-style internal-invariant guard already excluded by `pyproject.toml`'s `exclude_lines` from Task 1): confirm it matches one of the three `exclude_lines` patterns already configured; if it's a *new* legitimate pattern not yet covered by `exclude_lines`, add the specific line with `# pragma: no cover` rather than broadening `exclude_lines` (a per-line marker is more precise and auditable than a new blanket pattern).

- [ ] **Step 3: Repeat until every bucket passes, or the remaining gap is genuinely expensive to close**

Re-run Step 1's two commands after each fix. Stop and treat a remaining gap as a Low Priority follow-up (per ADR-0021's explicit cap — do not let this task balloon) only if closing it would require either: substantial new test infrastructure this phase didn't otherwise need (e.g. a new fixture category), or testing a genuinely hard-to-trigger real-hardware branch (e.g. a specific `torch`/CUDA failure mode already partially covered by Phase 20's real-GPU tests). If this point is reached, write the exact bucket name, percentage, and file(s) involved for the lead to add to `TASKS.md` during closure — do not silently leave it unrecorded.

- [ ] **Step 4: Verify frontend coverage the same way**

```bash
cd frontend && npx vitest run --coverage
```

Apply the same genuinely-untested-vs-defensive triage as Step 2 to any `src/**` file below 70% on any metric.

- [ ] **Step 5: Run the full quality gate (backend + frontend)**

```bash
uv run --extra dev python -m ruff check .
uv run --extra dev python -m mypy
uv run --extra dev python -m pytest -q --cov=backend/app --cov-report=term-missing --cov-report=json
uv run --extra dev python scripts/check_coverage.py coverage.json
cd frontend && npm test && npx tsc -b && npm run build && npm run build:electron && npm run lint && npx vitest run --coverage
```

Expected: all green; `check_coverage.py` exits 0 or the remaining gap is fully documented for Task 10.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "test: close coverage gaps found against ADR-0021's per-layer thresholds"
```

(If no gaps were found in Step 1 at all — every bucket already passed — skip Steps 2–5's remediation content and simply report "no remediation needed" instead of an empty commit.)

---

## Task 9: Manual QA checklist

**Files:**
- Create: `docs/engineering/testing/manual-qa-checklist.md`

**Interfaces:** None — documentation only.

- [ ] **Step 1: Write the checklist**

Create `docs/engineering/testing/manual-qa-checklist.md`:

```markdown
# Manual QA Checklist

> Converts handbook part 14 (Testing Strategy)'s "Manual Testing" and
> "Release Checklist" sections into an actual reusable checklist
> (ADR-0021). Run before any phase closure that touches UI/UX, and in
> full before a release candidate (Phase 25).

## UI Responsiveness

- [ ] Every page loads without a visible layout shift after data arrives
- [ ] Long lists (Project Library, Queue) scroll smoothly with 20+ items
- [ ] No UI action blocks the renderer for more than ~200ms (dev tools
      Performance tab, or just visible jank)

## Accessibility

- [ ] Every interactive element (button, link, form field) is reachable
      via Tab, in a sensible order
- [ ] Every form field has an associated, visible label
- [ ] Color is never the only signal for state (e.g. error text has an
      icon or wording, not just red color)

## Keyboard Shortcuts

- [ ] Every documented shortcut (check `frontend/src/` for a shortcuts
      registry/help panel) actually fires the action it claims to
- [ ] No shortcut fires unexpectedly while a text input has focus

## Timeline / Translation Review

- [ ] Editing a Khmer translation and marking it reviewed persists after
      a page reload
- [ ] The waveform view renders correctly for both a short and a longer
      real audio segment (not just synthetic test fixtures)

## Settings

- [ ] Changing each settings tab's values persists after an app restart
- [ ] An invalid value (e.g. out-of-range concurrency) is rejected with
      a clear error, not a silent failure

## Export Wizard

- [ ] Each export format (MP4/MOV/MKV/WAV/MP3/SRT/VTT) actually produces
      a valid file, verified by opening/playing it or checking it with
      `ffprobe`
- [ ] Export of a project with a failed or in-progress job degrades
      gracefully (clear messaging, not a crash)

## Smoke Test (run every phase closure)

- [ ] Import a real video
- [ ] Run it through the full pipeline (or confirm each stage
      individually via the Queue page)
- [ ] Confirm the dashboard reflects genuine, non-zero activity
      afterward

## Release Checklist (Phase 25 gate — not every phase)

- [ ] All automated tests pass (backend + frontend, CI green)
- [ ] No known critical defects open
- [ ] Documentation (`ROADMAP.md`, `TASKS.md`, ADRs) reflects the actual
      shipped state
- [ ] This full checklist has been run manually at least once against a
      packaged build, not just `npm run dev`/`uv run uvicorn`
```

- [ ] **Step 2: Verify the file renders as valid Markdown**

```bash
python3 -c "
from pathlib import Path
text = Path('docs/engineering/testing/manual-qa-checklist.md').read_text()
assert text.startswith('# Manual QA Checklist')
assert text.count('- [ ]') >= 15
print('ok:', text.count('- [ ]'), 'checklist items')
"
```

Expected: prints `ok: N checklist items` with `N >= 15`, confirming the file was written with real checklist content, not a stub.

- [ ] **Step 3: Commit**

```bash
git add docs/engineering/testing/manual-qa-checklist.md
git commit -m "docs: add manual QA checklist (ADR-0021 WP-3, handbook part 14)"
```

---

## Task 10: Phase closure (LEAD ONLY — not part of any sub-agent dispatch)

**Files:**
- Modify: `ROADMAP.md`
- Modify: `TASKS.md`

**Interfaces:** None — documentation/governance only.

This task is performed directly by the lead after reviewing and merging WP-3, exactly like every prior phase's closure (e.g. `05fe0db "docs: close Phase 20"`). It is listed here for completeness/traceability, not for sub-agent dispatch — per this project's standing governance, sub-agents never edit `ROADMAP.md`/`TASKS.md`.

- [ ] **Step 1: Flip the ROADMAP.md milestone**

In `ROADMAP.md`'s Project Progress table, change Phase 21's status from `⬜ Not Started` to `✅ Complete`. Update the "Current Sprint"/"Next Milestone" sections to name Phase 22 (Plugin System) as current, not yet started — mirroring the exact structure Phase 20's closure left behind for Phase 21.

- [ ] **Step 2: Rewrite TASKS.md for the Phase 22 sprint**

Replace the "Current Phase"/"Sprint Goal"/"Definition of Done"/"Work Packages" sections with a `TASKS.md` state matching this project's established closure pattern: Phase 21 marked `✅ Complete` with a one-paragraph summary (final backend/frontend test counts, what CI now enforces, what was deferred and why — cite ADR-0021 and the design spec by path), and Phase 22 named as next, "not yet planned."

- [ ] **Step 3: Verify no other doc references need updating**

```bash
grep -n "Phase 21" ROADMAP.md TASKS.md ARCHITECTURE_DECISIONS.md
```

Confirm every remaining "Phase 21" reference is either historical (past-tense, in a closed section) or the new closure summary — none should still say "not yet planned" or "Not Started" outside of Phase 22's own now-current entry.

- [ ] **Step 4: Commit**

```bash
git add ROADMAP.md TASKS.md
git commit -m "docs: close Phase 21 -- Testing & Quality Assurance"
```

---

## Self-Review Notes (from writing this plan)

* **Spec coverage:** all five ADR-0021 scope decisions map to tasks — CI (Tasks 1–4), coverage enforcement (Tasks 1–4, remediated in Task 8), scenario tests (Tasks 5–7), manual QA doc (Task 9), closure (Task 10). Frontend E2E and curated benchmark media are deliberately absent — they were scoped OUT, not forgotten.
* **A production bug was found while researching this plan, not invented for it**: `run_startup_recovery()` (Task 5's target) is real, wired into `app.main`'s lifespan, and had zero test coverage anywhere before this plan — confirmed by grep, not assumed. Task 5's tests are written to assert what the *already-correct-looking* code does; Step 2 of that task explicitly tells the implementer to treat a failure as a real bug report, not a reason to weaken the assertion.
* **`StageRegistry.register()`'s real signature was verified, not guessed**, before finalizing this plan: it is `register(self, worker: StageWorker) -> None` (single-arg, reads `worker.stage` itself), confirmed by reading `backend/app/workers/registry.py` directly. An earlier draft of Task 7 guessed a two-argument `register(stage, worker)` form; caught and corrected during this plan's self-review, before being presented as final.
