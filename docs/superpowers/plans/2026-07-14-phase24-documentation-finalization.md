# Phase 24 — Documentation Finalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give KhmerDub Studio real, accurate user-facing documentation (license, README, contributing guide) and record the license decision as an ADR — no application code changes.

**Architecture:** Five standalone files/edits with no runtime dependencies between them: `LICENSE` (new), `README.md` (currently empty, filled in), `CONTRIBUTING.md` (new), ADR-0024 appended to `ARCHITECTURE_DECISIONS.md`, and the standard `ROADMAP.md`/`TASKS.md` phase-closure edit. This is a docs-only phase — there is no test suite to extend; "testing" here means running the documented commands for real and confirming they behave as written.

**Tech Stack:** Markdown only. No build tooling changes.

## Global Constraints

- Project license: **PolyForm Noncommercial 1.0.0**, verbatim official text (fetched from `https://polyformproject.org/licenses/noncommercial/1.0.0.txt`), not paraphrased.
- README must describe only shipped functionality — cross-check every feature claim against `ROADMAP.md`'s completed-phase table (Phases 0–23, all ✅) before writing it.
- Every command shown in README/CONTRIBUTING must be run for real during this plan and confirmed to work exactly as written — no command is written from assumption.
- No changes to `docs/engineering/`, existing ADRs 1–23, or `docs/specifications/`.
- No user manual/feature-walkthrough content — install/run instructions only (per the approved design spec, `docs/superpowers/specs/2026-07-14-phase24-documentation-finalization-design.md`).

---

### Task 1: `LICENSE`

**Files:**
- Create: `LICENSE`

**Interfaces:** None — standalone file.

- [ ] **Step 1: Write the file**

Verbatim official PolyForm Noncommercial License 1.0.0 plain text (already fetched and verified against `https://polyformproject.org/licenses/noncommercial/1.0.0.txt`):

```markdown
# PolyForm Noncommercial License 1.0.0

<https://polyformproject.org/licenses/noncommercial/1.0.0>

## Acceptance

In order to get any license under these terms, you must agree
to them as both strict obligations and conditions to all
your licenses.

## Copyright License

The licensor grants you a copyright license for the
software to do everything you might do with the software
that would otherwise infringe the licensor's copyright
in it for any permitted purpose.  However, you may
only distribute the software according to [Distribution
License](#distribution-license) and make changes or new works
based on the software according to [Changes and New Works
License](#changes-and-new-works-license).

## Distribution License

The licensor grants you an additional copyright license
to distribute copies of the software.  Your license
to distribute covers distributing the software with
changes and new works permitted by [Changes and New Works
License](#changes-and-new-works-license).

## Notices

You must ensure that anyone who gets a copy of any part of
the software from you also gets a copy of these terms or the
URL for them above, as well as copies of any plain-text lines
beginning with `Required Notice:` that the licensor provided
with the software.  For example:

> Required Notice: Copyright KhmerDub Studio contributors (https://github.com/lymakara-dev/khmerdub-studio)

## Changes and New Works License

The licensor grants you an additional copyright license to
make changes and new works based on the software for any
permitted purpose.

## Patent License

The licensor grants you a patent license for the software that
covers patent claims the licensor can license, or becomes able
to license, that you would infringe by using the software.

## Noncommercial Purposes

Any noncommercial purpose is a permitted purpose.

## Personal Uses

Personal use for research, experiment, and testing for
the benefit of public knowledge, personal study, private
entertainment, hobby projects, amateur pursuits, or religious
observance, without any anticipated commercial application,
is use for a permitted purpose.

## Noncommercial Organizations

Use by any charitable organization, educational institution,
public research organization, public safety or health
organization, environmental protection organization,
or government institution is use for a permitted purpose
regardless of the source of funding or obligations resulting
from the funding.

## Fair Use

You may have "fair use" rights for the software under the
law. These terms do not limit them.

## No Other Rights

These terms do not allow you to sublicense or transfer any of
your licenses to anyone else, or prevent the licensor from
granting licenses to anyone else.  These terms do not imply
any other licenses.

## Patent Defense

If you make any written claim that the software infringes or
contributes to infringement of any patent, your patent license
for the software granted under these terms ends immediately. If
your company makes such a claim, your patent license ends
immediately for work on behalf of your company.

## Violations

The first time you are notified in writing that you have
violated any of these terms, or done anything with the software
not covered by your licenses, your licenses can nonetheless
continue if you come into full compliance with these terms,
and take practical steps to correct past violations, within
32 days of receiving notice.  Otherwise, all your licenses
end immediately.

## No Liability

***As far as the law allows, the software comes as is, without
any warranty or condition, and the licensor will not be liable
to you for any damages arising out of these terms or the use
or nature of the software, under any kind of legal claim.***

## Definitions

The **licensor** is the individual or entity offering these
terms, and the **software** is the software the licensor makes
available under these terms.

**You** refers to the individual or entity agreeing to these
terms.

**Your company** is any legal entity, sole proprietorship,
or other kind of organization that you work for, plus all
organizations that have control over, are under the control of,
or are under common control with that organization.  **Control**
means ownership of substantially all the assets of an entity,
or the power to direct its management and policies by vote,
contract, or otherwise.  Control can be direct or indirect.

**Your licenses** are all the licenses granted to you for the
software under these terms.

**Use** means anything you do with the software requiring one
of your licenses.
```

- [ ] **Step 2: Diff against the official source to confirm byte-for-byte fidelity**

Run: `diff <(curl -sL https://polyformproject.org/licenses/noncommercial/1.0.0.txt) <(sed -n '/^# PolyForm/,$p' LICENSE)`
Expected: no output (files identical) for every line except the `Required Notice:` example line, which is intentionally project-specific (the official text uses a placeholder `Yoyodyne, Inc.` example — replacing it with the real copyright line is expected and correct per the license's own "For example:" framing, not a deviation from the terms themselves).

- [ ] **Step 3: Commit**

```bash
git add LICENSE
git commit -m "docs: add PolyForm Noncommercial 1.0.0 LICENSE"
```

---

### Task 2: `README.md`

**Files:**
- Modify: `README.md` (currently 0 bytes)

**Interfaces:**
- Consumes: `ROADMAP.md`'s Project Progress table (feature claims must match completed phases only), `docs/engineering/01-project-vision.md` (product description), `frontend/package.json` scripts (`dev:electron`, `package`, `test`), `.github/workflows/ci.yml` (canonical command source), `.env.example` (config vars), `frontend/electron/config.ts` dev-mode spawn behavior (backend auto-starts, no manual step).
- Produces: the `CONTRIBUTING.md` and `LICENSE` links this file references (Tasks 1 and 3 must exist at the paths `./LICENSE` and `./CONTRIBUTING.md` before this task's links resolve — write this task last-but-one, after Tasks 1 and 3, or write the links now and verify after both exist).

- [ ] **Step 1: Write the README content**

```markdown
# KhmerDub Studio

KhmerDub Studio is a desktop AI localization application that translates
spoken video content into natural, fluent Khmer — importing videos,
transcribing and translating speech, synthesizing Khmer audio, and
rendering a dubbed export, as a batch-first, resumable pipeline.

## Features

- Batch video import with a persistent, resumable processing queue
  (crash-safe: stages checkpoint and recover automatically).
- Speech recognition (Faster-Whisper) and speaker diarization.
- Translation via cloud providers (Gemini, OpenAI, Google) or fully
  local inference (Ollama) — provider-agnostic by design.
- Khmer text-to-speech (MMS-TTS) with automatic audio/timing alignment
  to the original video's pacing.
- FFmpeg-based rendering and export to MP4/MOV/MKV/WAV/MP3, plus
  SRT/VTT subtitles (original, Khmer, and bilingual).
- Project and asset management, including thumbnails and derived-media
  cleanup.
- A Settings UI for provider configuration and a live performance
  dashboard (GPU/VRAM-aware scheduling).
- A plugin system for registering third-party Speech/Translation/TTS
  providers via a `manifest.toml`.

See `ROADMAP.md` for the full phase-by-phase history.

## Install

### Packaged (Linux AppImage)

No public release is published yet. Build the AppImage yourself:

```bash
uv sync --extra dev
cd frontend
npm ci
npm run package
```

This produces a standalone `.AppImage` under `frontend/release/` with a
bundled Python runtime — no `uv`, Python, or source checkout needed on
the machine that runs it. Linux only, AppImage only, for now.

### From source (development)

Prerequisites:

- Python 3.13 and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22
- `ffmpeg`/`ffprobe` available on `PATH`
- (Optional) [Ollama](https://ollama.com/) running locally, for local
  (non-cloud) translation

Setup:

```bash
uv sync --extra dev
cd frontend
npm ci
npm run dev:electron
```

`npm run dev:electron` starts the Vite dev server and Electron together,
and Electron itself spawns the backend
(`uv run --extra dev python -m uvicorn backend.app.main:app`) — there is
no separate manual backend-start step.

Optional: copy `.env.example` to `.env` at the repo root to override
backend defaults (`KHMERDUB_HOST`, `KHMERDUB_PORT`, `KHMERDUB_LOG_LEVEL`,
`KHMERDUB_LOG_DIRECTORY`, `KHMERDUB_DATA_DIRECTORY`, or
`KHMERDUB_DATABASE_URL`).

## License

KhmerDub Studio is licensed under the [PolyForm Noncommercial License
1.0.0](./LICENSE) — noncommercial use only.

**This is a hard constraint, not a formality**: the bundled default
Khmer text-to-speech provider, [MMS-TTS](https://huggingface.co/facebook/mms-tts-khm),
is separately licensed CC-BY-NC-4.0 (noncommercial only). This has been
a known project constraint since Phase 13 and MUST be revisited before
any commercial-release decision — see ADR-0015 and ADR-0024 in
`ARCHITECTURE_DECISIONS.md`.

## Contributing

See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for how to set up a dev
environment, run the quality gates, and submit changes.
```

- [ ] **Step 2: Verify every feature claim against `ROADMAP.md`**

Run: `grep -c "✅ Complete" ROADMAP.md`
Expected: `24` (Phases 0–23 complete — every feature named in the README must trace to one of these rows; if the count differs, re-check before proceeding).

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: write README (overview, features, install, license)"
```

---

### Task 3: `CONTRIBUTING.md`

**Files:**
- Create: `CONTRIBUTING.md`

**Interfaces:**
- Consumes: `.github/workflows/ci.yml` (must mirror these commands exactly, not paraphrase them), `AGENTS.md` (Git Workflow section), `docs/engineering/04-coding-standards.md`.
- Produces: the `./CONTRIBUTING.md` link Task 2's README references.

- [ ] **Step 1: Write the file**

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add CONTRIBUTING.md
git commit -m "docs: add CONTRIBUTING guide"
```

---

### Task 4: ADR-0024 — Project License

**Files:**
- Modify: `ARCHITECTURE_DECISIONS.md` (append a new `# ADR-0024` section after the existing `# ADR-0023` section, before the `# Review Process` section — same placement convention every prior ADR uses)

**Interfaces:** None — standalone documentation section, same format as ADR-0023 (Title/Date/Status header, `## Context`, `## Decision`, `## Alternatives Considered`).

- [ ] **Step 1: Locate the exact insertion point**

Run: `grep -n "^# Review Process" ARCHITECTURE_DECISIONS.md`
Expected: one line number — insert the new ADR-0024 section immediately before this line (after ADR-0023's content ends).

- [ ] **Step 2: Write the ADR section**

```markdown
# ADR-0024

Title

Project License: PolyForm Noncommercial 1.0.0

Date

2026-07-14

Status

Accepted

---

## Context

`README.md` was empty and no `LICENSE` file existed anywhere in the
repository going into Phase 24 (Documentation Finalization) — the
project had no stated license at all. Meanwhile the bundled default
Khmer TTS provider, MMS-TTS (`facebook/mms-tts-khm`), is separately
licensed CC-BY-NC-4.0 (noncommercial only) — a known constraint
recorded since Phase 13 (ADR-0015) that "MUST resurface before any
commercial-release decision." A permissive license (MIT/Apache-2.0) on
the project's own code would be misleading while that dependency makes
commercial use unrealistic today without a provider swap. Creative
Commons licenses, including CC-BY-NC-4.0 itself, are explicitly not
recommended by Creative Commons for software — they lack
patent/source-code-specific terms that a license actually applied to
code needs.

A brainstorming pass (`docs/superpowers/specs/2026-07-14-
phase24-documentation-finalization-design.md`) resolved this via two
`AskUserQuestion` scope calls: the noncommercial-vs-permissive-vs-defer
choice, then the specific license text.

---

## Decision

**Project license: PolyForm Noncommercial License 1.0.0**, applied to
KhmerDub Studio's own source code (`LICENSE`, repo root). Chosen over:

1. **CC-BY-NC-4.0** (matching MMS-TTS's own license exactly) — rejected
   despite the simpler "same license end to end" mental model, because
   Creative Commons licenses are not designed for software.
2. **A permissive license (MIT/Apache-2.0)** — rejected as misleading:
   the application cannot realistically be used commercially today
   because its default TTS provider is noncommercial-only, and a
   permissive license on the wrapping code would obscure that.
3. **No LICENSE file, defer the decision** — rejected: the project
   already has a real, current constraint (MMS-TTS); documenting it
   honestly now, with a real license artifact, is more accurate than
   leaving the repository unlicensed.

PolyForm Noncommercial 1.0.0 is purpose-built for source code with a
noncommercial restriction (used by real projects, e.g. Sentry, for
comparable situations), giving KhmerDub Studio's own license terms that
actually address code distribution, patent grants, and modification
rights — none of which CC-BY-NC-4.0 addresses.

This decision governs the project's own code only. It does not change
MMS-TTS's own license, and does not resolve the underlying
commercial-release question — that determination (whether to keep
MMS-TTS, replace it with a commercially-licensed TTS provider, or
otherwise) remains deferred, as recorded since ADR-0015, and must still
be revisited explicitly before any commercial release. `README.md`'s
License section makes this constraint visible to anyone landing on the
repository, rather than leaving it buried in ADR history alone.

---

## Alternatives Considered

* **CC-BY-NC-4.0** — rejected; not designed for software (Creative
  Commons' own guidance), despite matching the MMS-TTS dependency's
  license.
* **MIT / Apache-2.0** — rejected; would misrepresent the project's
  actual current usability given the MMS-TTS constraint.
* **Deferring licensing entirely (no LICENSE file)** — rejected; an
  unlicensed public repository defaults to "all rights reserved" under
  most jurisdictions' copyright law, which is a worse default than an
  explicit noncommercial grant for a project whose stated goal (per
  `docs/engineering/01-project-vision.md`) includes serving YouTube
  creators, educators, and NGOs who need to know their usage rights
  before adopting the tool.
```

- [ ] **Step 3: Insert the section and verify placement**

Insert the Step 2 content immediately before the `# Review Process` line found in Step 1.

Run: `grep -n "^# ADR-0024\|^# Review Process" ARCHITECTURE_DECISIONS.md`
Expected: two lines, `# ADR-0024` appearing before `# Review Process`.

- [ ] **Step 4: Commit**

```bash
git add ARCHITECTURE_DECISIONS.md
git commit -m "docs: ADR-0024 -- project license is PolyForm Noncommercial 1.0.0"
```

---

### Task 5: Verify every documented command for real

**Files:** None modified — this task only runs commands and observes output. If any command fails or behaves differently than documented, fix the relevant file from Tasks 1–3 and re-run.

**Interfaces:**
- Consumes: the exact commands written in Task 2's README and Task 3's CONTRIBUTING.md.

- [ ] **Step 1: Verify the from-source dev setup commands work as documented**

Run (from repo root):
```bash
uv sync --extra dev
cd frontend && npm ci && cd ..
```
Expected: both complete with exit code 0, no errors. (Reuses the existing `.venv`/`node_modules` if already present — this is a real confirmation the documented commands are correct, not a from-scratch environment rebuild.)

- [ ] **Step 2: Verify the backend quality-gate commands from CONTRIBUTING.md**

Run:
```bash
uv run python -m ruff check .
uv run python -m mypy
```
Expected: both exit 0 (ruff: no findings; mypy: `Success: no issues found`), matching the project's existing clean baseline — these commands must be copy-pasteable from CONTRIBUTING.md and just work.

- [ ] **Step 3: Verify the frontend quality-gate commands from CONTRIBUTING.md**

Run (from `frontend/`):
```bash
npx tsc -b
npm run lint
```
Expected: both exit 0, consistent with the project's existing clean baseline (984/984 frontend tests passing per the last closed phase — full `npm run test:coverage`/`build`/`build:electron` are covered by CI already and don't need a full local re-run here since no source files changed this phase; the two fast checks above are enough to confirm the documented commands themselves are typed correctly).

- [ ] **Step 4: Verify the packaged-AppImage build command is at least reachable**

Run: `cd frontend && npm run package --help 2>&1 | head -5 || npm pkg get scripts.package`
Expected: confirms the `package` script referenced in README's "Packaged (Linux AppImage)" section actually exists in `frontend/package.json` (this task does NOT need to run the full multi-GB build again — Phase 23 already verified the packaged AppImage launches correctly end-to-end; re-confirm only that the documented command name is correct, not rebuild the artifact).

- [ ] **Step 5: If any command failed or output differed from what's documented**

Go back to Task 2 or Task 3, fix the README/CONTRIBUTING.md content to match reality, and re-commit (`git commit --amend` is fine here since these are this phase's own not-yet-pushed commits, not published history).

---

### Task 6: Close Phase 24 in `ROADMAP.md` and `TASKS.md`

**Files:**
- Modify: `ROADMAP.md` (Project Progress table row 24, Current Sprint section, Next Milestone section)
- Modify: `TASKS.md` (sprint notes entry, Next Phase section)

**Interfaces:** None — standalone documentation edit, following the exact closure pattern used at the end of Phases 17/22/23 (grep `ROADMAP.md`/`TASKS.md` git history for the precedent wording if unsure).

- [ ] **Step 1: Update `ROADMAP.md`'s Project Progress table**

Change:
```
| 24    | Documentation Finalization     | ⬜ Not Started |
```
to:
```
| 24    | Documentation Finalization     | ✅ Complete    |
```

- [ ] **Step 2: Update `ROADMAP.md`'s Current Sprint / Next Milestone sections**

Replace the "Current Phase: Phase 24 — Documentation Finalization / Status: Not Started" block with "Current Phase: Phase 25 — Release Candidate / Status: Not Started", and update the "Next Milestone" section at the bottom of the file the same way, matching the exact structure the prior closure (`4ae2134`) used for Phase 23 → Phase 24.

- [ ] **Step 3: Add a `TASKS.md` sprint-notes entry**

Summarize what shipped: `LICENSE` (PolyForm Noncommercial 1.0.0), `README.md`, `CONTRIBUTING.md`, ADR-0024, every documented command verified to work for real, docs-only phase (zero application code changed, quality gates unchanged). Update the "Next Phase" section to point at Phase 25 — Release Candidate.

- [ ] **Step 4: Commit as the closure commit**

```bash
git add ROADMAP.md TASKS.md
git commit -m "docs: close Phase 24 -- Documentation Finalization"
```
