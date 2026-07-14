# Phase 24 — Documentation Finalization: Design Spec

Date: 2026-07-14
Status: Approved (brainstormed via `AskUserQuestion`, three scope calls)

## Purpose

Phases 1–23 built a feature-complete desktop app with an extensive
*internal* engineering doc set (23-part handbook, `ARCHITECTURE_DECISIONS.md`,
`ROADMAP.md`, `TASKS.md`, `IMPLEMENTATION_SPEC.md`, `AGENTS.md`,
`ENGINEERING.md`). None of that is user-facing. `README.md` is currently
0 bytes, and there is no `LICENSE`, `CONTRIBUTING.md`, or install guide
anywhere in the repo. Phase 24 closes that gap so the project has real
docs ahead of Phase 25 — Release Candidate.

This phase produces **documentation only** — no application code changes.

## Scope decisions (from brainstorming)

1. **Primary goal: user-facing docs**, not a reconciliation pass over the
   internal handbook/ADRs (those already serve their purpose as an
   internal record and stay as-is).
2. **README covers four things**: project overview + current feature set,
   install/run instructions (packaged AppImage + from-source dev setup),
   license (including the MMS-TTS constraint), and a contributing pointer.
3. **Project license: PolyForm Noncommercial 1.0.0** — chosen over
   CC-BY-NC-4.0 (which Creative Commons itself doesn't recommend for
   software — it lacks source-code/patent-specific terms) and over a
   permissive license (MIT/Apache-2.0 would be misleading: the app
   cannot realistically be used commercially today because its default
   TTS provider, MMS-TTS, is CC-BY-NC-4.0). This is a real decision with
   lasting consequence, recorded via ADR rather than picked silently.

## Deliverables

### 1. `LICENSE` (new, repo root)
Full text of PolyForm Noncommercial 1.0.0, copyright line for the
project.

### 2. `README.md` (currently empty, repo root)
Sections, in order:
- **Title + one-line description**: AI-powered desktop app for
  translating videos into natural Khmer speech (per
  `docs/engineering/01-project-vision.md`'s Purpose).
- **Features**: derived from `ROADMAP.md`'s completed-phase list (Phases
  0–23, all ✅) — batch video import, queue engine with resume, speech
  recognition, speaker diarization, translation (cloud + local Ollama),
  Khmer TTS (MMS-TTS), audio sync, rendering, export (MP4/MOV/MKV/WAV/
  MP3/SRT/VTT), asset management, settings & provider management,
  performance dashboard, plugin system. Phrase as shipped capability,
  not aspirational — cross-check against ROADMAP before writing.
- **Install**:
  - *Packaged (Linux AppImage)*: no public release exists yet (37
    commits ahead of `origin/main`, CI produces an artifact but nothing
    is published) — document `npm run package` (from `frontend/`) to
    build the AppImage locally, output path, and note this is the only
    packaged target today (Phase 23 scope: Linux-only).
  - *From source (dev setup)*: prerequisites (Python 3.13, `uv`, Node
    22, `ffmpeg`/`ffprobe` on `PATH`); `uv sync --extra dev` once at
    repo root; `cd frontend && npm ci`; `npm run dev:electron` — this
    single command starts Vite, Electron, AND auto-spawns the backend
    via `uv run --extra dev python -m uvicorn backend.app.main:app`
    (confirmed via `frontend/electron/config.ts`'s dev-mode
    `createShellConfig` branch — no separate manual backend-start step
    needed).
  - Optional: `.env.example` → `.env` for backend config overrides
    (`KHMERDUB_HOST`/`PORT`/`LOG_LEVEL`/etc.), Ollama for local
    translation.
- **License**: states PolyForm Noncommercial 1.0.0, with an explicit,
  visible callout that the bundled MMS-TTS provider is separately
  CC-BY-NC-4.0 (non-commercial constraint has applied since Phase 13;
  MUST be revisited before any commercial-release decision).
- **Contributing**: short pointer to `CONTRIBUTING.md`.

### 3. `CONTRIBUTING.md` (new, repo root)
- Points to `AGENTS.md` (agent operating rules) and
  `docs/engineering/04-coding-standards.md` for humans contributing too.
- How to run the quality gates locally, mirroring `.github/workflows/ci.yml`
  exactly (so the doc can't drift from what CI actually enforces):
  - Backend: `uv run python -m ruff check .`, `uv run python -m mypy`,
    `uv run python -m pytest -q --cov=backend/app --cov-report=term-missing`,
    `uv run python scripts/check_coverage.py coverage.json`.
  - Frontend (from `frontend/`): `npx tsc -b`, `npm run lint`,
    `npm run test:coverage`, `npm run build`, `npm run build:electron`.
- PR expectations: small focused commits, one concern per commit
  (matches `AGENTS.md`'s Git Workflow section).

### 4. ADR-0024 (`ARCHITECTURE_DECISIONS.md`)
Records the license decision: PolyForm Noncommercial 1.0.0 for the
project's own code, rationale (MMS-TTS's CC-BY-NC-4.0 makes a
permissive license misleading today; PolyForm is purpose-built for
source code unlike CC-BY-NC-4.0), and the standing commitment to
revisit at any future commercial-release decision (same commitment
already tracked since Phase 13, now given a concrete license artifact
to revisit alongside it).

### 5. `ROADMAP.md` / `TASKS.md`
Standard closure pattern: Phase 24 row → ✅ Complete, Current
Sprint/Next Milestone sections rewritten for Phase 25 — Release
Candidate, sprint notes entry summarizing what shipped.

## Out of scope (explicit)

- No changes to the internal engineering handbook, ADRs 1–23, or any
  `docs/specifications/` content — those already serve their purpose.
- No full end-user manual/walkthrough (e.g. "how to review a
  translation," "how to use the timeline") — only install/run docs, per
  the brainstorming answer (user manual was not selected in scope).
- No resolution of the MMS-TTS commercial-license question itself —
  only making the constraint visible and giving it a concrete license
  artifact (PolyForm) to revisit against. The actual "can we ship this
  commercially" decision stays deferred, as it has been since Phase 13.
- No code changes of any kind.

## Verification approach

This phase has no automated test suite to extend — verification is:
1. Read-through each new/changed doc for factual accuracy against
   actually-shipped features (cross-check `ROADMAP.md`'s completed-phase
   table, not aspirational scope).
2. Actually run the documented commands (`uv sync --extra dev`,
   `npm ci`, `npm run dev:electron`, `npm run package`) rather than
   trusting them by inspection — confirm the app genuinely launches via
   the exact steps README describes.
3. Confirm `LICENSE` text is the unmodified, correct PolyForm
   Noncommercial 1.0.0 text.
4. Standard quality gates (ruff/mypy/pytest, tsc/lint/test/build) still
   pass unchanged, since no source files are touched — a quick
   confirmation run, not new coverage.

## Definition of Done

- `LICENSE`, `README.md`, `CONTRIBUTING.md` all written and accurate.
- ADR-0024 recorded in `ARCHITECTURE_DECISIONS.md`.
- Every documented command verified to actually work as written.
- `ROADMAP.md`/`TASKS.md` updated, Phase 24 closed, Phase 25 — Release
  Candidate set as the next milestone.
