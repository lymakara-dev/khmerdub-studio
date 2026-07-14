# Contributing to KhmerDub Studio

## For AI coding agents

Read `AGENTS.md` first — it defines the operational rules for any AI
agent working in this repository (read order, scope rules, folder
ownership, completion checklist). `ENGINEERING.md` and the handbook
under `docs/engineering/` define the architecture those rules assume.

## Dev environment

See the "From source (development)" section of `README.md` for setup.

## Quality gates

These mirror `.github/workflows/ci.yml` exactly — a change is not ready
until all of these pass locally.

Backend (from the repo root):

```bash
uv run python -m ruff check .
uv run python -m mypy
uv run python -m pytest -q --cov=backend/app --cov-report=term-missing --cov-report=json
uv run python scripts/check_coverage.py coverage.json
```

Frontend (from `frontend/`):

```bash
npx tsc -b
npm run lint
npm run test:coverage
npm run build
npm run build:electron
```

See `docs/engineering/04-coding-standards.md` for style conventions
beyond what the linters enforce.

## Submitting changes

- Keep commits small, focused, and descriptive — one concern per
  commit (see `AGENTS.md`'s Git Workflow section).
- Every new feature needs tests; a feature isn't complete if it can't
  be reasonably verified.
- Update `ROADMAP.md`/`TASKS.md`/`ARCHITECTURE_DECISIONS.md` when a
  change affects project milestones or architecture — see `AGENTS.md`'s
  Documentation Rules.
