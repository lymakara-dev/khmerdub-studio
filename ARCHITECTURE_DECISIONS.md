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

# ADR-0009

Title

Video Import: Batch Request Shape, Checksum Algorithm, Duplicate Handling,
and the Video List Endpoint

Date

2026-07-06

Status

Accepted

---

## Context

Phase 7 implements video import. Part 20 names only `POST /videos/import`,
`GET /videos/{id}`, and `DELETE /videos/{id}` — it defines no request
payload, no response shape, and no endpoint for listing a project's
videos. Part 09/22 require checksum-based duplicate detection (part 19's
`uq_videos_project_id_checksum` unique constraint already enforces it at
the schema level) but name no checksum algorithm. Import Videos and folder
import (part 13/21) can select many files at once, so the endpoint must
handle a batch, not a single file.

---

## Decision

**Request shape**: `POST /videos/import` accepts
`{ "project_id": "<uuid>", "paths": ["<absolute path>", ...] }`. Paths are
resolved client-side (native file dialog, folder walk, or drag-and-drop)
and revalidated server-side per part 15 (File System Security: reject
unsafe paths, no symlink traversal outside the resolved path, must exist
and be a regular file).

**Response shape**: import is partial-success, not all-or-nothing — one
bad file must not block the rest of a folder import. The response reports
per-path outcomes: `imported: Video[]` for files that were probed,
deduplicated, and persisted, and `skipped: [{ path, code, message }]` for
everything else, using `INVALID_MEDIA` (part 20's registry) for
unsupported formats/corrupt files/ffprobe failures and a new
`DUPLICATE_VIDEO` code for checksum collisions within the same project
(including collisions against another path in the same batch, not only
against already-persisted rows).

**Checksum algorithm**: SHA-256 over the full file, read in fixed-size
chunks (never loaded whole into memory — part 05's streaming
requirement). Chosen over a partial/sampled hash (e.g. size + first/last N
MB) for correctness: a partial hash risks false "duplicate" or false
"unique" results on files that differ only in the middle, and part 19
literally specifies a "checksum," not an approximate fingerprint. Revisit
only if streaming SHA-256 is measured to be a real bottleneck on typical
import sizes — no speculative optimization now.

**Video list endpoint**: `GET /videos?project_id=<uuid>` (required query
parameter), mirroring WP-2's `GET /jobs?status=` precedent rather than
inventing a nested `/projects/{id}/videos` route part 20 does not define.

---

## Alternatives Considered

All-or-nothing batch import (reject the whole request if any file fails)
— rejected: folder import routinely mixes valid and invalid files (part
21: "Duplicate" already anticipated as a per-file outcome in the Import
Videos dialog), and failing the whole batch on one bad file is a worse
user experience than importing what validates.

Partial/sampled checksum (size + first/last N MB) — rejected: cheaper but
unsound; see Decision above.

Nested `/projects/{id}/videos` listing route — rejected: part 20 defines
no such route, and the query-parameter style already has precedent from
Phase 6 (`/jobs?status=`); introducing a second listing convention in the
same API adds inconsistency without a corresponding benefit.

---

## Consequences

Benefits

One import call handles the common case (folder/multi-select) without a
client-side loop of single-file requests, while still surfacing
per-file errors precisely.

Checksum correctness holds regardless of where in a file two videos
differ.

Risks

Streaming a full-file SHA-256 for every imported video adds import
latency proportional to file size; acceptable for now, revisit only if
measured as a real bottleneck.

`DUPLICATE_VIDEO` is a new error code alongside part 20's example list
(`INVALID_MEDIA`, `JOB_NOT_FOUND`, ...) — the registry is documented as
examples, not exhaustive, so this follows the same accepted-extension
convention as ADR-0008's `QUEUE_BUSY`.

---

## Migration Strategy

None — part 19's `videos` table, its `uq_videos_project_id_checksum`
constraint, and the domain `VideoRepository`/`Video` entity already exist
from Phase 4 and require no schema change.

---

## Related Documents

09 Video Processing

15 Security & Performance

19 Database ERD & Schema Specification

20 API & IPC Specification

22 FFmpeg Cookbook

---

# ADR-0010

Title

FFmpeg Core Pipeline: Stage Wiring, Asset Storage, and Asset Delivery

Date

2026-07-07

Status

Accepted

---

## Context

Phase 8 gives the Queue Engine (Phase 6) its first two real stage
workers — `validate` and `extract_audio` — and produces the first real
generated files (part 19's `assets` table has sat unused since Phase 4).
Several things part 09/10/19/22 leave unresolved:

* Part 10's canonical `STAGE_ORDER` (ADR-0008) has no `thumbnail` or
  `waveform` stage — only `extract_audio` — but part 09's Media Pipeline
  diagram shows "Generate Waveform" as its own step after "Extract
  Audio," and part 22 says to generate it "immediately after audio
  extraction." Thumbnails appear in neither the part 10 stage list nor
  the part 09 pipeline diagram at all.
* Phase 7's TASKS.md Risks explicitly deferred "wiring an imported video
  to a job" to "Phase 8+" — Phase 6's `create_job` is dev/test-only and
  nothing calls it from real video import yet.
* No document says where generated files live on disk, what the
  waveform's data format is, what timestamp a thumbnail is captured at,
  or how a binary/JSON asset reaches the renderer given the established
  "renderer never calls the backend directly" rule (Phase 2 ruling) and
  the all-JSON IPC envelope convention every phase has used so far.
* Part 09's Validation list includes "Available disk space," but Phase
  6 already built a `ResourceManager` that delays scheduling under low
  resources — a job-level `validate` stage doing the same check would be
  redundant.

---

## Decision

**Stage-to-artifact mapping**: waveform generation is not a separate
`STAGE_ORDER` entry (ADR-0008 is not reopened) — it runs as the second
half of the existing `extract_audio` stage, computed from the audio this
same stage just extracted (part 22: "single pass... immediately after
audio extraction"). Thumbnail generation is not a queue stage at all: it
has no entry in part 10's canonical pipeline and doesn't need one — it
runs **synchronously inside `ImportVideo`** (Phase 7 WP-1), alongside the
FFprobe validation that command already performs, so a video shows its
real thumbnail in the library the moment it is imported rather than
waiting on a job the user hasn't started.

**Automatic job creation, manual start**: `ImportVideo` calls
`create_job(video.id)` for every successfully imported video (this *is*
the "wiring" Phase 7 deferred), promoting `create_job` out of its
dev/test-only status. It does **not** call `enqueue_job`/start it — the
job is created in `created` status and left for the user to submit via
the Queue page's existing Start control (Phase 6 WP-4). Auto-starting
would make that control meaningless for fresh imports and would silently
spend CPU/GPU the moment a user drops in a folder of videos; a `created`
job sitting in the Queue page, ready to start, is the more honest state
for a phase where only 2 of 9 stages have real implementations. Job
creation failure is logged and does not fail the import batch — the
video row already committed is a strictly better outcome than losing it
over a job-row insert failure.

**Real `validate` stage**: confirms `Video.source_path` still exists and
is a readable regular file (reusing Phase 7's `infrastructure/filesystem`
path-validation helper), because the file may have been moved or deleted
between import and the user pressing Start. It does **not** re-run
FFprobe (already done at import) or check disk space (already the
`ResourceManager`'s job) — duplicating either would be dead work.
Failure reports the new non-retryable `SOURCE_FILE_MISSING` code.

**Real `extract_audio` stage**: runs
`ffmpeg -y -i <source_path> -vn -ac 1 -ar 16000 <audio.wav>` (part 22)
via `asyncio.to_thread` around a synchronous `subprocess.run`, mirroring
`enqueue_job`'s existing sync-work-in-async-engine bridge — no new async
subprocess machinery. A video with no audio track (`Video.audio_codec is
None`, already known from import-time probing) is not a failure: the
stage skips extraction/waveform entirely and completes normally, since a
silent video is a legitimate input, not invalid media. A real ffmpeg
failure reports the existing `INVALID_MEDIA` code (already classified
non-retryable by `retry_policy.py`); a subprocess timeout reports the
existing `TIMEOUT` code (already classified retryable) — no new error
codes needed for this stage.

**Waveform format**: JSON peaks — `{sampleRate, durationMs, peaks: [[min,
max], ...]}` at a fixed bucket count (1000) — computed directly from the
just-extracted mono 16 kHz WAV's PCM samples using the stdlib `wave` +
`array` modules, not a second FFmpeg decode (single-pass, part 22) and
not a new `numpy`/`soundfile` dependency (none exists in `pyproject.toml`
today; JSON peaks need only integer min/max per bucket, well within
stdlib reach). Chosen over an FFmpeg `showwavespic` PNG: a fixed-
resolution image can't redraw cleanly at arbitrary Timeline (Phase 14)
zoom levels, while peak data can.

**Thumbnail**: one representative JPEG per video (project/timeline
*preview strips* at 10-second intervals, part 22's other stated use, are
deferred until Phase 14's Timeline actually consumes them — same
narrower-than-aspirational-spec posture Phase 6 WP-4 took on the Queue
View's columns), captured at 1 second into the video (or the midpoint
for videos shorter than 2 seconds, to dodge black/fade-in first frames),
max width 320px preserving aspect ratio (part 22's recommended default).

**Storage location**: `<data_directory>/media/<video_id>/{audio.wav,
waveform.json, thumbnail.jpg}` — a new subdirectory beside the existing
`backups/` under `Settings.data_directory`, keeping every backend-
generated artifact (backups, now media) under one configured root
instead of writing into the user's project directory or source-file
folder. `Asset.file_path` stores the resolved absolute path (matching
`Video.source_path`'s existing convention — the part 15 "never log full
paths" ruling governs *logging*, not what a DB column stores).
`delete_video` (Phase 7) is extended to best-effort unlink a deleted
video's `media/<video_id>/` directory after the DB transaction commits;
failure is logged, not raised — the DB rows are the source of truth and
a stray directory of derived cache files is a harmless leak, not a
correctness problem.

**Asset delivery to the renderer**: a new `GET /videos/{id}/assets`
endpoint (part 20 extension, mirroring the `/jobs/{id}/logs` and
`/jobs/{id}/stages` sub-resource pattern) returns each asset's `id`,
`asset_type`, and a uniform base64-encoded `content_base64` of the raw
file bytes — for every asset type, including the waveform's JSON file,
not just binary ones. One field for every type keeps the backend
free of per-type branching and keeps the response inside the existing
all-JSON envelope (no new binary content-type ever crosses the IPC
boundary); the frontend `atob`s and either builds a `data:image/jpeg`
URL (thumbnail) or `JSON.parse`s the decoded text (waveform). Thumbnails
are capped at 320px JPEG so the base64 inflation (~33%) stays small.
Assets are **not** inlined into `VideoData`/the video list response —
that would bloat every `GET /videos?project_id=` call with thumbnail
bytes for a whole library; the frontend fetches per-video, same
posture as the jobs sub-resources.

**Video-to-job linkage surfaced to the frontend**: `VideoData` gains a
nullable `job_id` (the video's linked job, from Phase 8's own
`create_job` call) rather than adding a new `GET /jobs?video_id=`
filter — in practice each video has exactly one job (retry reuses the
existing job row; nothing creates a second one), so a denormalized field
answers "does this video have a job, and which one" in the same call the
video library already makes, instead of a second round-trip per video.

---

## Alternatives Considered

A dedicated `waveform`/`thumbnail` entry in `STAGE_ORDER` — rejected:
reopens ADR-0008's canonical vocabulary for artifacts part 10 never
listed as pipeline stages; thumbnails in particular have no queue
dependency at all (no heavy decode, no benefit from checkpointing).

Auto-starting the job `enqueue_job` immediately after `create_job` —
rejected: see Decision; makes the Queue page's Start control meaningless
for the common case and starts real work the instant a folder import
finishes, with no user confirmation.

FFmpeg `showwavespic` PNG waveform — rejected: fixed resolution, doesn't
redraw at arbitrary zoom; see Decision.

A `numpy`-based peak computation — rejected: no numeric dependency
exists yet; stdlib `wave`/`array` is sufficient for integer min/max
peaks over a mono 16-bit PCM stream and avoids adding a dependency
before anything actually needs it (Speaker Analysis/Speech Recognition
phases may introduce one later on their own terms).

Serving asset files as raw bytes over a dedicated binary HTTP
response — rejected: every other endpoint in this app returns the part
20 JSON envelope over both HTTP and IPC; a binary response would need
new handling in the main-process proxy layer, the IPC contract, and the
renderer for artifacts small enough that base64 costs nothing that
matters.

Inlining assets into `VideoData` — rejected: see Decision (list-response
bloat).

---

## Consequences

Benefits

Closes the loop Phase 6 and Phase 7 both left open: imported videos now
get a real, startable job, and the Queue page (built with nothing to
show since Phase 6) gets real data.

No new dependencies, no new async subprocess pattern, no reopened
ADR-0008 vocabulary — every mechanism here is an established pattern
applied to new content.

Risks

`create_job` failing after a successful video import leaves a video
with no linked job and no user-facing way to create one later — accepted
or now (extremely unlikely: it is a single-row insert with no external
I/O); flag if it is ever actually observed.

Base64 inflation and JSON-wrapping every asset fetch is wasteful for
much larger future asset types (e.g., full preview-strip sprite sheets
in Phase 14) — acceptable for today's small single-JPEG/small-JSON
assets; revisit the delivery mechanism if a future phase's asset sizes
make it a real cost.

The synchronous thumbnail generation inside `ImportVideo` adds latency
to the import call proportional to one ffmpeg frame-seek per file — small
per file, but a large folder import will feel it; revisit only if
measured as a real bottleneck (same posture ADR-0009 took on the
checksum cost).

---

## Migration Strategy

None — the `assets` table, `Asset` entity, and `VideoRepository.save_asset`/
`list_assets` already exist unchanged from Phase 4. `Settings.data_directory`
already exists; only a new `media/` subdirectory convention under it is
introduced, created on first write.

---

## Related Documents

09 Video Processing

10 Queue System

15 Security & Performance

19 Database ERD & Schema Specification

20 API & IPC Specification

22 FFmpeg Cookbook

---

# ADR-0011

Title

Speech Recognition: Provider Layer Scope, Shipped Providers, Stage
Semantics, and the Transcript Read API

Date

2026-07-08

Status

Accepted

---

## Context

Phase 9 gives the pipeline its first AI stage: a real
`speech_recognition` worker replacing the Phase 6 no-op. Parts 07/08/18
leave several things unresolved:

* Parts 08/18 specify a full provider SDK — manifests, plugin discovery,
  SDK semantic versioning, hot-swapping, capability filtering — but the
  roadmap assigns provider *management* to Phase 18 (Settings & Provider
  Management) and the plugin model to Phase 21 (Plugin System). How much
  of the SDK does the first provider-consuming phase actually build?
* Part 23 recommends both local (Faster-Whisper) and cloud (Whisper API,
  Google Speech) providers, and IMPLEMENTATION_SPEC lists all of them
  under this phase's "Build" — but cloud providers need secure API-key
  storage (part 08: "Secure API key storage"), which does not exist yet
  and belongs to Phase 18.
* Part 07's pipeline diagram shows Audio Normalization, Voice Activity
  Detection, and Language Detection as separate steps between
  `extract_audio` and `speech_recognition`, but ADR-0008's canonical
  `STAGE_ORDER` has no such stages.
* Part 20 defines no transcript endpoints at all, and part 19's
  `transcripts`/`transcript_segments`/`speakers` tables (built in Phase
  4) have never been written to.
* No document names the concrete Whisper model size, device selection,
  or how a multi-gigabyte first-run model download is handled.

---

## Decision

**Provider layer scope**: this phase builds the minimal core of parts
08/18 in `backend/app/providers/` (the part 03 location): a
`SpeechProvider` ABC with part 08's contract (`initialize()`,
`health_check()`, `transcribe()`, `shutdown()`), typed result models
(detected language, per-segment start/end/text/confidence), and a plain
in-code provider registry resolving a category to its configured
instance. Manifests, plugin discovery, SDK versioning, hot-swap, and
capability filtering are deferred to Phases 18/21 — the same
narrower-than-aspirational-spec posture as Phase 6's Queue View columns
and Phase 8's preview strips. Application code requests the interface
from the registry, never a concrete class (part 08), so widening the
registry later does not touch call sites.

**Shipped providers**: Faster-Whisper (local) only. Cloud providers
(Whisper API, Google Speech, Deepgram) require secure API-key storage
that Phase 18 owns; shipping them now would mean inventing key storage
ahead of its phase. The `SpeechProvider` interface is deliberately shaped
so a cloud implementation is a drop-in later. `faster-whisper` becomes a
pinned production dependency (the first AI dependency in
`pyproject.toml`).

**Model/device configuration**: three new `Settings` fields —
`whisper_model` (default `large-v3`, part 23's recommendation for the
target hardware), `whisper_device` (default `auto`), and
`whisper_compute_type` (default `auto`). The model is loaded lazily on
first use and downloaded by faster-whisper's built-in Hugging Face hub
fetch on first run; a download or load failure is a stage failure with
the existing retryable `PROVIDER_UNAVAILABLE` code, not a crash. If CUDA
initialization fails on `auto` (missing cuDNN, unsupported GPU), the
provider falls back to CPU with a logged warning rather than failing the
stage — a slow transcription beats a dead pipeline.

**Normalization/VAD/language detection are folded in, not stages**:
ADR-0008's `STAGE_ORDER` is not reopened. Faster-Whisper's built-in VAD
filter (`vad_filter=True`) and native language detection run inside the
`speech_recognition` stage — the same fold-in posture as ADR-0010's
waveform ruling. Part 07's separate Audio Normalization step is deferred
entirely: Whisper is robust to unnormalized input, and adding a
normalization pass now would be speculative; revisit only if
transcription quality is measurably poor on real content.

**Stage semantics**: the real `SpeechRecognitionWorker` reads the
video's `audio` asset (the Phase 8 `extract_audio` output — already
mono 16 kHz WAV, exactly Whisper's preferred input) rather than
re-decoding the source video. A video with no audio asset (silent video
— `extract_audio` completed with nothing) completes the stage normally
with no transcript, consistent with `extract_audio`'s own skip. On
success it persists one `Transcript` row (provider id, detected
language, mean segment confidence, and the provider's raw segment output
as `raw_json`) plus its ordered `TranscriptSegment` rows (sequence,
`start_ms`/`end_ms`, text, confidence) through the existing Phase 4
`TranscriptRepository` — the first writes to those tables. Segment
progress is reported through the existing `report_progress` seam using
segment end-time over audio duration. Error mapping: model
load/download failure → `PROVIDER_UNAVAILABLE` (retryable, already
classified); unreadable/corrupt audio → `INVALID_MEDIA`
(non-retryable, already classified). A re-run of the stage (retry after
a mid-stage failure) deletes the video's previous transcripts before
persisting anew — segments are batch-inserted, and a partial transcript
from a failed attempt must not survive alongside the retry's output.

**Transcript read API** (part 20 accepted extension, no write
endpoints — transcripts are produced by the pipeline only):
`GET /transcripts?video_id=<uuid>` (required query parameter, mirroring
ADR-0009's `GET /videos?project_id=`), `GET /transcripts/{id}`, and
`GET /transcripts/{id}/segments` (mirroring the jobs sub-resource
pattern). New 404 code `TRANSCRIPT_NOT_FOUND` following the established
`*_NOT_FOUND` convention; unknown `video_id` on the list route is
`VIDEO_NOT_FOUND`. `raw_json` stays server-side — the API returns typed
fields only.

**Frontend scope**: `transcript:*`/`backend:*` data proxies per the
established per-endpoint convention, and a minimal read-only transcript
view reachable from the video row (segments with timestamps, text, and
confidence). Part 21's full Transcript Editor (speaker column, Khmer
column, editing, search/replace) belongs to the translation/refinement
phases that create that data.

**Testing**: the provider takes an injectable model factory, so the
entire suite runs with a fake model — no network, no model download, no
GPU dependency in tests (part 08: "Testability through mocks"). The
stage worker is tested against a fake `SpeechProvider` registered in the
registry. Real end-to-end transcription happens in the phase's live
check with a small real model (`whisper_model=tiny` via environment
override).

---

## Alternatives Considered

Building the full part 18 SDK now (manifests, discovery, versioning) —
rejected: one built-in provider does not need plugin discovery, and
Phase 18/21 own that surface; building it speculatively risks reworking
it when real requirements arrive.

Shipping the Whisper API cloud provider alongside — rejected: no secure
key storage exists (Phase 18); an environment-variable-only key would
become de-facto key storage and preempt the real design.

A separate `language_detection` stage — rejected: reopens ADR-0008's
vocabulary; Whisper detects language natively during transcription
(part 23 itself prefers "Whisper language detection").

Persisting transcripts inside the provider — rejected: providers are
stateless engines (part 08); persistence belongs to the stage worker in
the application layer, keeping the provider testable and reusable.

Nested `/videos/{id}/transcripts` listing route — rejected: ADR-0009
already established the query-parameter listing convention
(`?video_id=`), and two listing conventions in one API is worse than
either alone.

---

## Consequences

Benefits

The first AI stage lands on the smallest provider surface that still
honors part 08's interface contract, so cloud providers and the Phase 18
management UI extend rather than rework it.

Transcripts become real data for every later phase (diarization,
translation, TTS, the Transcript Editor) without schema changes.

Risks

`large-v3` as the default model means a ~3 GB first-run download and
~4–5 GB VRAM at float16; acceptable on the part 23 target hardware, and
configurable down (`medium`, `small`, `tiny`) for constrained machines.
Revisit the default if first-run experience proves painful.

The 8 GB target GPU cannot hold large-v3 alongside a future TTS/render
workload; part 23 already mandates "a single heavy inference pipeline
runs at a time," and the Phase 6 scheduler's one-AI-pipeline concurrency
limit enforces exactly that.

Folding VAD/language detection into the stage means their outputs are
only as observable as the transcript fields that carry them; if a later
phase needs standalone VAD regions, it will need its own extraction.

---

## Migration Strategy

None — part 19's `transcripts`/`transcript_segments`/`speakers` tables,
entities, and repository exist unchanged from Phase 4. `faster-whisper`
is added as a pinned dependency; three new `Settings` fields have
defaults, so no environment change is required.

---

## Related Documents

07 AI Pipeline

08 Provider System

18 Provider SDK Specification

19 Database ERD & Schema Specification

20 API & IPC Specification

23 AI Model Benchmark Guide

---

# Future ADR Numbers

Reserve numbers sequentially.

ADR-0012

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
