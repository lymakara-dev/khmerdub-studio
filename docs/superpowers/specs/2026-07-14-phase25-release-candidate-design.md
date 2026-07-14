# Phase 25 — Release Candidate: Design Spec

Date: 2026-07-14
Status: Approved (brainstormed via `AskUserQuestion`, five scope calls)

## Purpose

Phase 25 is the final roadmap phase before ROADMAP.md's "Final Release
Goal" (KhmerDub Studio Version 1.0). The old `IMPLEMENTATION_SPEC.md`
framing for this milestone: documentation complete (done, Phase 24),
packaging works (done, Phase 23), bugs fixed, benchmarks recorded,
"ready for public beta." The engineering handbook's deployment part
(`docs/engineering/16-deployment-roadmap.md`) describes a far larger
aspirational release process (CHANGELOG, code signing, security
scanning, multi-platform packages, public publish) — matching this
project's established pattern (precedent: ADR-0023's Context section),
this phase scopes down from that text via explicit choices with the
user, not silently.

## Scope decisions (from brainstorming)

1. **This phase produces a final QA + polish pass, not a public
   release.** No git tag, no public artifact publish, no CHANGELOG —
   those remain a separate action the user takes when ready. This
   closes out ROADMAP.md's phase list; it does not itself constitute
   "releasing."
2. **The known-broken pyannote.audio/torchaudio diarization import is
   in scope to actually fix**, not just re-document — real diarization
   is an advertised feature currently silently non-functional
   (graceful-degrade masks it from users). If no working fix exists,
   document the exact blocker precisely rather than leave a stale note.
3. **Benchmarks = objective performance metrics on real content**
   (per-stage timing, GPU/VRAM usage, output file sizes from actually
   running the pipeline), not subjective human-graded quality scoring
   — there's no curated dataset or rubric to do the latter credibly in
   one phase (already deferred in Phase 21 for exactly this reason).
4. **The MMS-TTS commercial-license reckoning stays deferred** — this
   phase makes no public/commercial distribution decision, so the
   "MUST resurface before any commercial-release decision" trigger
   (tracked since Phase 13/ADR-0015) is not pulled this phase.
5. **The full Low Priority backlog stays deferred** (Windows/macOS
   packaging, deb/rpm, auto-update, backup-retention policy,
   Diarization plugin category, plugin config passing, Settings
   "Plugins" tab, Frontend E2E) — none of it is a bug or a quality-
   validation gap; it's feature/distribution expansion work that
   doesn't block a QA pass.

## Deliverables

### 1. Manual QA checklist run (real, live app)

Run all 21 items in `docs/engineering/testing/manual-qa-checklist.md`
against the actual running app via the established CDP-driven
technique (`npx vite` + `npx electron . --remote-debugging-port=9222`,
driving `window.khmerdub`/real DOM clicks via Node's native
`WebSocket`). Record pass/fail per item. Fix any real bug found before
closing the phase; a failing item that reveals a genuine defect blocks
closure, a failing item that reveals a documentation-only gap (e.g. a
shortcut that was never actually implemented) gets corrected in
whichever doc claimed it existed.

### 2. Diarization import fix

**Root cause, verified directly, not assumed:**
`pyannote.audio==3.3.2` imports `torchaudio.AudioMetaData` at import
time; this environment's `torchaudio==2.11.0` no longer has that
attribute (reproduced: `AttributeError: module 'torchaudio' has no
attribute 'AudioMetaData'`). Separately, `torch==2.12.1` and
`torchaudio==2.11.0` are themselves a mismatched pair — PyPI's
`torchaudio` has no release past `2.11.0`, so it can never catch up to
newer `torch` releases; this looks like an upstream `torchaudio`
deprecation in progress, not a one-off version-pinning mistake.

**The fix path, found by checking PyPI directly:** `pyannote.audio`
has a current `4.0.7` release whose `requires_dist` drops the
`torchaudio`-based I/O path in favor of a new `torchcodec` dependency,
and only requires `torch>=2.8.0`/`torchaudio>=2.8.0` — both already
satisfied by this environment's versions. Plan: bump
`pyannote.audio==3.3.2` → `pyannote.audio==4.0.7` in `pyproject.toml`,
add `torchcodec` as a new dependency, `uv sync`, and verify `import
pyannote.audio` succeeds where it previously crashed.

**What "fixed" means given no Hugging Face token exists in this
environment** (verified: `Settings.huggingface_token` defaults `None`,
nothing in `.env`/environment sets it): full end-to-end diarization
inference stays unverifiable here regardless of this fix — that's a
separate, already-documented precondition (TASKS.md Risks). This task
fixes and verifies the *import/pipeline-construction* path specifically
(confirm `import pyannote.audio` succeeds, and that
`PyannoteDiarizationProvider`'s existing token-check-before-network-call
short-circuit is what actually stops inference now, not an
`AttributeError` crash before that check is ever reached).

**Provider code impact — investigate, don't assume:**
`backend/app/providers/pyannote_diarization_provider.py` isolates all
real `pyannote.audio` usage behind one lazy factory function
(`_default_pipeline_factory`, calling `Pipeline.from_pretrained`) and a
narrow `PipelineLike`/`AnnotationLike` Protocol describing only
`__call__` and `.itertracks(yield_label=True)`. `pyannote.audio` 4.x is
a major version bump and may have changed this surface — check the
actual installed 4.0.7 API before assuming zero code changes are
needed; update the Protocol/factory only if the real API differs.

**If genuinely infeasible** (e.g. `pyannote.audio` 4.x still doesn't
import, or its API changed in a way that needs disproportionate
rework): revert the dependency bump, and rewrite the TASKS.md Risks
entry with the precise, current blocker (exact error, exact versions
tried) rather than leaving the existing note stale.

### 3. Performance benchmarks

Process 1-2 real videos end-to-end through the full pipeline (import →
render/export). Record, per stage: wall-clock duration, peak GPU/VRAM
usage (reuse the `GET /system/metrics` endpoint from Phase 20's
scheduler work), and resulting output file sizes. Write results to a
new `docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md`,
following the format `docs/engineering/23-ai-model-benchmark-guide.md`
already establishes. This is evidence the pipeline works end-to-end on
real content with real numbers attached — not a curated dataset or
quality rubric (explicitly out of scope, matching Phase 21's deferral).

### 4. Closure

`ROADMAP.md`/`TASKS.md`: mark Phase 25 ✅ Complete — the last row in
the Project Progress table. Since there is no Phase 26, the "Current
Sprint"/"Next Milestone" sections note the roadmap itself is complete;
the "Final Release Goal" section gets a short status note that all
prerequisite phases are done, without asserting a public release has
happened (that remains the user's separate call).

## Out of scope (explicit)

- No git tag, no public artifact publish, no CHANGELOG.
- No resolution of the MMS-TTS commercial-license question.
- No work on any Low Priority backlog item (Windows/macOS packaging,
  deb/rpm, auto-update, backup-retention policy, Diarization plugin
  category, plugin config passing, Settings "Plugins" tab, Frontend
  E2E).
- No curated benchmark dataset or human-graded AI quality scoring.
- No code signing, no security scanning tooling.

## Execution approach

Executed directly by the lead in-session, not dispatched to a
sub-agent — the manual QA checklist needs a live GUI check (this
project's established pattern: the lead performs real end-to-end/live
verification personally, e.g. Phase 13's TTS check, Phase 23's AppImage
launch) and the diarization fix needs real, iterative
dependency-resolution feedback against this specific machine's GPU/CUDA
environment.

## Verification approach

- QA checklist: each of the 21 items exercised for real against the
  live app, pass/fail recorded, any failure investigated and fixed
  before closure.
- Diarization fix: `uv run python -c "import pyannote.audio"` must
  succeed (currently crashes); existing `pytest` suite for this
  provider must still pass unchanged; if the provider code needed
  changes, new/updated tests cover them.
- Benchmarks: the recorded numbers come from an actual pipeline run on
  real video content this session, not estimated or copied from an
  earlier phase's notes.
- Standard quality gates (ruff/mypy/pytest, tsc/lint/test/build) pass
  after any code change this phase produces.

## Definition of Done

- Manual QA checklist run in full; any real bug found is fixed.
- The diarization import crash is either genuinely fixed and verified,
  or the exact current blocker is freshly documented.
- Real pipeline benchmark numbers recorded in `docs/benchmarks/`.
- `ROADMAP.md`/`TASKS.md` updated, Phase 25 closed as the roadmap's
  final phase.
- All standard quality gates pass.
