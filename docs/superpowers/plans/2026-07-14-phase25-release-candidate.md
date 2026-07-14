# Phase 25 — Release Candidate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close out the roadmap with a final QA + polish pass: fix the known diarization import crash, run the full manual QA checklist for real, record real performance benchmarks, and mark Phase 25 (the last roadmap phase) complete. No public release/tag/publish.

**Architecture:** Three independent verification/fix passes (diarization dependency fix, live QA checklist, live benchmark run) followed by a standard roadmap-closure edit. Unlike Phase 24, this phase touches real backend dependencies and may touch application code depending on what the QA pass and diarization investigation find.

**Tech Stack:** Python/uv (backend dependency), Electron/CDP (live QA check), existing pytest suite.

## Global Constraints

- No git tag, public artifact publish, or CHANGELOG this phase.
- No work on any Low Priority backlog item (Windows/macOS packaging, deb/rpm, auto-update, backup-retention policy, Diarization plugin category, plugin config passing, Settings "Plugins" tab, Frontend E2E).
- No MMS-TTS commercial-license decision this phase — stays deferred.
- Every benchmark number must come from an actual pipeline run this session, not estimated.
- Standard quality gates (backend: ruff/mypy/pytest; frontend: tsc/lint/test/build) must pass after any code change.

---

### Task 1: Fix the pyannote.audio/torchaudio diarization import crash

**Files:**
- Modify: `pyproject.toml:16` (`"pyannote.audio==3.3.2"` → `"pyannote.audio==4.0.7"`, add `"torchcodec"` to the dependencies list)
- Possibly modify: `backend/app/providers/pyannote_diarization_provider.py` (only if the real 4.0.7 API differs from what the existing `PipelineLike`/`AnnotationLike` Protocols and `_default_pipeline_factory` assume)
- Test: `backend/tests/unit/test_diarization_provider.py`, `backend/tests/unit/test_provider_registry.py`, `backend/tests/integration/test_providers_api.py` (must still pass unchanged, since these test against the injectable `pipeline_factory`/fakes, not the real package)

**Interfaces:**
- Consumes: `Settings.huggingface_token` (`backend/app/config/settings.py:80`, defaults `None`, unset in this environment — full inference stays unverifiable here regardless of this fix).
- Produces: `import pyannote.audio` must succeed where it currently raises `AttributeError: module 'torchaudio' has no attribute 'AudioMetaData'`.

- [ ] **Step 1: Reproduce the current crash (baseline)**

Run: `uv run python -c "import pyannote.audio"`
Expected: `AttributeError: module 'torchaudio' has no attribute 'AudioMetaData'` (already reproduced during brainstorming — confirms the starting state before touching anything).

- [ ] **Step 2: Bump the dependency**

Edit `pyproject.toml`:
```toml
dependencies = [
    "alembic==1.16.2",
    "fastapi==0.115.14",
    "faster-whisper==1.2.1",
    "httpx==0.28.1",
    "numpy==2.5.1",
    "pyannote.audio==4.0.7",
    "pydantic-settings==2.10.1",
    "sqlalchemy==2.0.41",
    "torchcodec",
    "transformers==4.57.6",
    "uvicorn[standard]==0.34.3",
]
```
(Alphabetical position preserved for `pyannote.audio`; `torchcodec` inserted alphabetically between `sqlalchemy` and `transformers`.)

- [ ] **Step 3: Sync and attempt the import**

Run: `uv sync --extra dev && uv run python -c "import pyannote.audio; print('OK', pyannote.audio.__version__)"`
Expected: either `OK 4.0.7` (success — proceed to Step 4), or a new/different error (proceed to Step 7, the fallback path).

- [ ] **Step 4: If the import succeeded, check the real API against this codebase's Protocols**

Run:
```bash
uv run python -c "
from pyannote.audio import Pipeline
import inspect
print(inspect.signature(Pipeline.from_pretrained))
"
```
Expected: a signature compatible with the existing call site
(`Pipeline.from_pretrained(_PIPELINE_ID, use_auth_token=token)` in
`_default_pipeline_factory`, `pyannote_diarization_provider.py:131`).
If the parameter name changed (e.g. `use_auth_token` → `token`, a real
possibility across a major version bump), update that one call site to
match — this is the only place in the codebase that constructs a real
pipeline.

- [ ] **Step 5: Run the existing diarization test suite**

Run: `uv run python -m pytest backend/tests/unit/test_diarization_provider.py backend/tests/unit/test_provider_registry.py backend/tests/integration/test_providers_api.py -v`
Expected: all pass unchanged (these tests inject a fake `pipeline_factory` — they don't import the real `pyannote.audio` package — so a successful `uv sync` alone shouldn't break them; this step confirms it).

- [ ] **Step 6: Full backend quality gate**

Run: `uv run python -m ruff check . && uv run python -m mypy && uv run python -m pytest -q`
Expected: all clean, matching baseline (634 backend tests unaffected in count if no provider code changed; +/- a few if Step 4 required a code fix with its own new test).

- [ ] **Step 7 (fallback, only if Step 3 still failed): Document the precise current blocker**

If `pyannote.audio==4.0.7` still doesn't import cleanly (or another
error surfaces), revert `pyproject.toml` to `pyannote.audio==3.3.2`
(drop the `torchcodec` addition too), `uv sync` to restore the working
baseline, and replace the relevant `TASKS.md` Risks bullet (the one
starting "Real diarization is unverified in this environment...") with
the exact new finding: the precise error text, the exact versions
tried (`torch==2.12.1`, `torchaudio==2.11.0`, `pyannote.audio==4.0.7`),
and what a future fix would concretely need to investigate next. Skip
to Task 2 — this fallback still counts as fulfilling the design spec's
"if genuinely infeasible, document clearly" fallback.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock backend/app/providers/pyannote_diarization_provider.py TASKS.md
git commit -m "fix: pyannote.audio 4.0.7 upgrade resolves torchaudio import crash"
```
(Adjust the file list to whatever Steps 2-7 actually touched — omit
`pyannote_diarization_provider.py` from the add if Step 4 needed no
code change; use a `docs:` prefix instead of `fix:` and a message
describing the documented blocker if Step 7's fallback path was taken
instead.)

---

### Task 2: Run the manual QA checklist against the real live app

**Files:**
- Read (not modified unless a real bug is found): `docs/engineering/testing/manual-qa-checklist.md`
- Possibly modified: whichever frontend/backend file a real discovered bug lives in.

**Interfaces:**
- Consumes: the established live-check technique (`npx vite --port <free-port> --strictPort` + `VITE_DEV_SERVER_URL=http://localhost:<port> npx electron . --remote-debugging-port=9222`, driven via Node's native `WebSocket` against the CDP target, real DOM clicks preferred over raw `window.khmerdub` calls when checking UI state — per this project's established live-check precedent, e.g. Phase 17/18/20 sprint notes).

- [ ] **Step 1: Launch the app for real**

Run (from `frontend/`, using a free port — check `KHMERDUB_PORT`
isn't already held, per the Phase 16/17 port-conflict precedent):
```bash
npm run build:electron
KHMERDUB_PORT=8025 npx vite --port 5225 --strictPort &
VITE_DEV_SERVER_URL=http://localhost:5225 KHMERDUB_PORT=8025 npx electron . --remote-debugging-port=9225 &
```
Expected: both processes start; confirm via `curl -s http://localhost:8025/api/v1/health` that the backend reaches healthy before proceeding.

- [ ] **Step 2: Work through every item in `docs/engineering/testing/manual-qa-checklist.md`**

For each of the 21 checklist items, drive the real UI via CDP
(`Runtime.evaluate` for DOM queries/clicks, matching the established
technique) and record pass/fail. Group by the checklist's existing
sections (UI Responsiveness, Accessibility, Keyboard Shortcuts,
Timeline/Translation Review, Settings, and whatever sections follow —
read the full file before starting, since only the first ~40 lines
were seen during brainstorming).

- [ ] **Step 3: Investigate and fix any real failure found**

For each failing item: determine whether it's a genuine defect (fix
the code, add a regression test if the defect is the kind a test could
have caught) or a documentation drift (the checklist or another doc
claims behavior that was never built — correct the claim, don't build
new scope to match it, per this project's scope-discipline rule).

- [ ] **Step 4: Re-verify any fixed item against the live app**

Re-run the specific failing check against the (rebuilt, if code
changed) live app to confirm the fix actually works — not just that
the code changed.

- [ ] **Step 5: Clean up the live-check processes**

Identify PIDs via `pgrep -f electron` / `pgrep -f vite` (verify each
`/proc/<pid>/cwd` is this repo before killing, per the established
"never pkill broadly" caveat — the user's other project may also run
Vite), then `kill` them.

- [ ] **Step 6: Commit any fixes**

```bash
git add <changed files>
git commit -m "fix: <specific bug found during Phase 25 manual QA pass>"
```
(One commit per distinct fix if multiple unrelated bugs are found,
matching this project's "one concern per commit" convention — skip
this step entirely if the checklist found zero real defects.)

---

### Task 3: Real-content performance benchmark

**Files:**
- Create: `docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md`

**Interfaces:**
- Consumes: the real running app from Task 2 (reuse the same live launch if still up, or relaunch), `GET /api/v1/system/metrics` (Phase 20's GPU/VRAM metrics endpoint) polled during processing, `GET /api/v1/videos/{id}` and queue-status endpoints for per-stage timestamps.

- [ ] **Step 1: Pick 1-2 real video files**

Use whatever real, non-synthetic video content is already available in
this dev environment (check `backend/data/media/` or the user's own
sample files — do not fabricate synthetic content, since the whole
point is a real-content benchmark; if no real video exists, ask the
user for one rather than substituting a synthetic tone video, which
would produce zero segments and defeat the benchmark's purpose, per the
Phase 13/14 "pure-tone video produces zero segments" precedent).

- [ ] **Step 2: Import and process end-to-end through the real live app**

Import the video, let it run through the full queue (validate →
extract_audio → speech_recognition → speaker_detection → translation →
tts → audio_alignment → rendering → export). Record wall-clock start/
end timestamps for each stage transition (queue events via the SSE
endpoint, or poll job status).

- [ ] **Step 3: Capture GPU/VRAM usage during processing**

Poll `GET /api/v1/system/metrics` at a regular interval (e.g. every 5s)
while the job runs; record peak VRAM usage per stage where the metrics
endpoint's shape allows attributing it.

- [ ] **Step 4: Record output file sizes**

After export completes, record the resulting file sizes (rendered
MP4, any additional export formats produced) via `ls -la` on the
actual output paths the API returns.

- [ ] **Step 5: Write the benchmark doc**

Follow `docs/engineering/23-ai-model-benchmark-guide.md`'s existing
format. Include: source video duration/resolution, hardware (per
`docs/engineering/01-project-vision.md`'s Hardware Target table — this
dev machine), per-stage wall-clock duration, peak VRAM per stage,
output file sizes, and the date this benchmark was actually run.

- [ ] **Step 6: Commit**

```bash
git add docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md
git commit -m "docs: record real-content pipeline performance benchmark"
```

---

### Task 4: Close Phase 25 — the roadmap's final phase

**Files:**
- Modify: `ROADMAP.md` (Project Progress table row 25, Current Sprint section, Final Release Goal section)
- Modify: `TASKS.md` (sprint notes entry, Next Phase section)

**Interfaces:** None — standalone documentation edit, following the same closure pattern as every prior phase (see Phase 24's closure commit `168ee34` for the exact structural precedent), adapted since there is no Phase 26 to hand off to.

- [ ] **Step 1: Update `ROADMAP.md`'s Project Progress table**

Change:
```
| 25    | Release Candidate              | ⬜ Not Started |
```
to:
```
| 25    | Release Candidate              | ✅ Complete    |
```

- [ ] **Step 2: Update `ROADMAP.md`'s Current Sprint section**

Replace the "Current Phase" block with a note that every roadmap phase
(0-25) is now complete, and that public release (tagging, publishing
artifacts, a CHANGELOG) is a separate, not-yet-taken action — do not
claim a release has happened.

- [ ] **Step 3: Update `ROADMAP.md`'s Final Release Goal section**

Add a short status note under the existing "Release only after every
roadmap milestone is complete" line confirming that condition is now
met, without asserting the release itself has occurred.

- [ ] **Step 4: Add a `TASKS.md` sprint-notes entry**

Summarize what shipped this phase: the diarization fix outcome (fixed,
or precisely documented as still blocked), the QA checklist results
(N/21 passed, any bugs found and fixed), the real benchmark numbers'
location, and that Phase 25 closes the roadmap. Update the "Next Phase"
section to state there is no next phase — the roadmap is complete;
remaining work is the Low Priority backlog and any future initiative
the user starts separately.

- [ ] **Step 5: Commit as the closure commit**

```bash
git add ROADMAP.md TASKS.md
git commit -m "docs: close Phase 25 -- Release Candidate, roadmap complete"
```
