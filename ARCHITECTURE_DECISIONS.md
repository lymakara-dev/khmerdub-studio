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

# ADR-0012

Title

Speaker Analysis: Pyannote Diarization with Graceful Fallback, Pitch-Based
Gender Estimation, and the Segment-Speaker Assignment Path

Date

2026-07-08

Status

Accepted

---

## Context

Phase 10 gives `Stage.SPEAKER_DETECTION` (already named in ADR-0008's
canonical `STAGE_ORDER`) a real implementation. IMPLEMENTATION_SPEC's
older-numbered "Phase 7" lists this stage's scope as diarization, gender
estimation, and language detection — but language detection is already
done: ADR-0011's Faster-Whisper integration detects language natively
during `speech_recognition` and persists it on `Transcript.language`.
This ADR's scope is diarization and gender estimation only.

Two real, non-speculative constraints shape the decision below (verified
directly in this environment before writing any code):

* **Part 23 recommends Pyannote for diarization, but its pretrained
  pipelines are gated on Hugging Face.** Using them requires a human to
  accept a model license on huggingface.co and generate an access token
  — a manual step no agent can perform. Shipping code that hard-depends
  on this access would mean the phase cannot reach `completed` in this
  (or any fresh) environment without that manual step.
* **`pyannote.audio`'s dependency footprint is categorically heavier than
  anything added so far.** A verified dry-run install pulls in ~79
  packages: `pytorch-lightning`, `speechbrain`, `scikit-learn`, `pandas`,
  `optuna`, CUDA toolkit packages — a full training-framework stack, not
  a lean inference library. It does resolve cleanly in this environment
  (`torch==2.12.1`, `numpy==2.5.1` already present transitively via
  Phase 9's `faster-whisper`), so installation itself is not blocked —
  only real inference is, pending the token.

Part 07's Stage 8 (Gender Estimation) says "use pitch and diarization
metadata" but names no specific technique or library. Part 19's
`transcript_segments.speaker_id` already exists (Phase 4) but
`TranscriptRepository.add_segments` is insert-only — nothing anticipated
assigning a speaker to an already-persisted segment.

The lead surfaced this diarization-approach tradeoff to the user before
committing to it (heavy dependency + a precondition an agent cannot
satisfy). Decision: ship Pyannote per part 23's recommendation, with a
graceful single-speaker fallback when the token/model access is
unavailable — the option that keeps the door open for real diarization
the moment the user supplies a token, without ever blocking the pipeline
on that precondition.

---

## Decision

**Provider**: a `DiarizationProvider` ABC (part 08) implementing only
`detect_speakers()` and `estimate_gender()` — part 08 also lists
`estimate_language()`, but Whisper's native detection (ADR-0011) already
covers it; adding a redundant second implementation would be dead code,
not defensible completeness. `PyannoteDiarizationProvider` wraps
`pyannote.audio`'s pretrained `pyannote/speaker-diarization-3.1`
pipeline, lazy-loaded exactly like `FasterWhisperProvider` (lock-guarded,
`asyncio.to_thread`, an injectable pipeline factory so the test suite
never touches a real model or network).

**Hugging Face token**: a new `Settings.huggingface_token: str | None =
None` (env `KHMERDUB_HUGGINGFACE_TOKEN`), passed to
`Pipeline.from_pretrained(..., use_auth_token=token)`. This is
**categorically different** from ADR-0011's deferred "cloud provider API
key storage" (Phase 18): Pyannote runs entirely locally — the token
gates a one-time gated-model *download* from Hugging Face Hub, not a
recurring billed cloud API call. Phase 18's secure-storage concern
(rotation, per-request credential injection, ongoing cost) does not
apply to a one-time local model fetch, so a plain settings field is the
right weight for this, not a preemptive build of Phase 18's real
mechanism.

**Graceful fallback (the user's chosen option)**: when the token is
absent or pipeline construction/loading fails for any reason
(no access, no network, license not yet accepted, incompatible
environment), the stage does **not** fail the job. It logs a warning and
falls back to one implicit speaker (`label="SPEAKER_00"`,
`estimated_gender=None`, `confidence=None`) covering the transcript's
entire segment range. Diarization is a refinement (part 07: "preserve
speaker identity" is a goal, not a hard gate — part 07 already treats
Gender Estimation as user-correctable, implying the whole speaker
pipeline is soft), so a missing enhancement must never block the
pipeline from reaching `completed`. Real diarization becomes available
for free the moment a user supplies a valid token — no code change
needed.

**Gender estimation**: a documented-as-simple pitch (F0) heuristic —
autocorrelation-based mean fundamental-frequency estimation over each
detected speaker's voiced audio (sliced from the Phase 8 `audio` asset
using the speaker's assigned segment timestamps), computed with `numpy`
(now an explicit pinned dependency — already present transitively via
`faster-whisper`/`torch`, so this adds no new transitive weight, only a
direct pin for the code that imports it). Threshold: mean F0 below
~165 Hz → `male`, at or above → `female` (the conventional male/female
F0 crossover), `unknown` when too few voiced frames are found to
estimate reliably. This is explicitly a v1 heuristic baseline, not a
trained classifier — part 07 anticipates exactly this level of
uncertainty ("users may override incorrect predictions"), and overriding
is out of scope this phase (the read-only viewer posture continues; the
full Transcript Editor with correction UI is a later phase, same as
ADR-0011's deferral).

**Repository extension**: `TranscriptRepository` gains
`assign_speakers(assignments: Sequence[tuple[UUID, UUID]]) -> None` (a
batch `(segment_id, speaker_id)` bulk update) — extending the Phase 4
interface for a write path it didn't anticipate, the same category of
extension as Phase 8's promotion of `create_job` out of dev-only status.
`add_segments` stays insert-only; nothing about its contract changes.

**Stage semantics**: `SpeakerDetectionWorker` loads the job's video, its
canonical transcript (first entry from `list_for_video`, same "first is
canonical" posture ADR-0011 established for one-transcript-per-video),
and that transcript's segments and audio asset. No transcript (silent
video, Phase 9's own skip) or no audio asset → stage completes with
nothing to do — the skip chain continues rather than failing. Segments
are assigned to whichever diarization turn (or the single fallback
speaker) their midpoint falls within. A re-run deletes the transcript's
existing speakers before persisting the new set, in the same transaction
as the segment-speaker reassignment (ADR-0011's re-run-replaces posture,
now applied to speakers). The only real failure mode is the audio
asset's file missing on disk despite its row existing — `INVALID_MEDIA`,
same convention as Phase 9. A gender-estimation failure for one speaker
degrades to `estimated_gender=None` for that speaker rather than failing
the stage — maximally resilient, matching the "diarization is a soft
enhancement" posture throughout.

**API**: `GET /transcripts/{id}/speakers` (part 20 extension, mirroring
the existing `/segments` sub-resource) returns each speaker's `id`,
`label`, `estimated_gender`, `confidence`. `TranscriptSegmentData.
speaker_id` (already in the Phase 9 schema, always `null` until now)
starts being populated — no schema change needed there.

**Frontend**: extend the existing read-only transcript viewer
(ADR-0011) to show each segment's speaker label and estimated gender —
still no editing, still no correction UI (later phase).

**Testing**: exactly Whisper's pattern (ADR-0011) — an injectable
pipeline factory means the entire suite runs against a fake, never a
real Pyannote model, no network, no token required to develop or test
this phase. The live check in this environment will exercise the
**fallback path** (no token configured here), not real diarization —
documented plainly as an environmental limitation, not a defect; a user
who supplies `KHMERDUB_HUGGINGFACE_TOKEN` gets real diarization with no
code change.

---

## Alternatives Considered

A lighter non-Pyannote heuristic (pitch/energy-based speaker-change
detection) instead of Pyannote — considered and offered to the user;
not chosen. Rejected in favor of shipping the part-23-recommended
library now with a safe fallback, keeping the upgrade path to real
diarization a pure configuration change rather than a future
reimplementation.

Deferring diarization entirely, shipping only gender estimation this
phase — considered and offered; not chosen, for the same reason: the
fallback-covered Pyannote path costs little extra now and avoids
revisiting this phase later.

Failing the stage (or the whole job) when diarization is unavailable —
rejected: would make Phase 10 unable to reach `completed` in any
environment without a manually-obtained token, contradicting "ship
working software"; diarization is a refinement, not a hard dependency,
per part 07's own tolerance for imperfect speaker/gender data.

Building Phase 18's real secure credential storage now for the HF token
— rejected: categorically different risk profile (one-time local model
gate vs. recurring billed cloud credentials); a plain settings field is
the right-sized solution, not a preemptive build of unrelated
infrastructure.

A trained gender-classification model instead of a pitch heuristic —
rejected: no such model is in part 23's recommendations, and part 07's
own tolerance for user-correctable predictions signals a simple
heuristic is an acceptable v1.

---

## Consequences

Benefits

The phase ships working, testable code today, and getting real
diarization later is a one-line settings change for the user (add a
token), not a future re-architecture.

No new dependency category is introduced beyond what Phase 9 already
established (a lazy-loaded, injectable-factory local AI provider); the
pattern is now proven twice.

Risks

`pyannote.audio`'s dependency weight (torch training-framework stack) is
substantial; packaging/installer-size implications land in Phase 22
(same category of risk Phase 9 already flagged for `faster-whisper`, now
larger).

The pitch-based gender heuristic is a simple baseline, not a trained
classifier — expect misclassification on atypical voices; part 07
already anticipates this via user override, deferred to the Transcript
Editor phase.

Real diarization is entirely unverified in this environment (no token
available) — the live check demonstrates only the fallback path; the
lead flags this plainly rather than claiming untested behavior works.

---

## Migration Strategy

None for existing data — `speakers`/`transcript_segments.speaker_id`
(Phase 4) are unchanged. `TranscriptRepository` gains one new method
(`assign_speakers`); existing methods and their callers are untouched.
`pyannote.audio` and `numpy` become pinned dependencies;
`Settings.huggingface_token` defaults to `None`, so no environment
change is required to keep the existing test suite and fallback path
working.

---

## Related Documents

07 AI Pipeline

08 Provider System

19 Database ERD & Schema Specification

20 API & IPC Specification

23 AI Model Benchmark Guide

ADR-0011 (Speech Recognition: the sibling provider pattern this ADR
reuses for testability and lazy loading)

---

# ADR-0013

Title

Translation Engine: Segment-Level Schema Extension, Ollama Provider, and
Non-Graceful Failure Semantics

Date

2026-07-08

Status

Accepted

---

## Context

Phase 11 gives `Stage.TRANSLATION` (already named in ADR-0008's
canonical `STAGE_ORDER` — one stage, no fold-in ambiguity like Phases
9/10 faced) a real implementation. Unlike Speech Recognition and
Speaker Analysis, `ROADMAP.md` v2.0 splits this from Khmer Refinement
(part 07's Stage 11) into its own later phase (Phase 12) — this ADR's
scope is Stage 10 (Khmer Translation) only.

Three things needed resolving before writing any code:

* **A real schema gap.** Part 19's `translations` table (Phase 4)
  carries `transcript_id`, `source_text`, `translated_text`, `provider`,
  `reviewed`, `glossary_version` — but no `segment_id`. The ERD tree
  shows `Translation` as a sibling of `Segments` under `Transcript`, and
  `TtsOutput` links 1:1 to one `Translation` row, strongly implying one
  `Translation` per segment (a segment's text, translated) — but
  nothing on the table records *which* segment. Without that link, a
  later phase (Audio Alignment, Rendering) has no way to place a
  translated/dubbed line back at its original segment's timing.
* **Provider availability differs completely from Phase 10.** Ollama is
  installed and already running in this environment (`ollama --version`
  responds, several models already pulled) — no gated model, no token,
  no manual precondition. This phase can genuinely exercise a **real**
  local translation call in its live check, unlike Phase 10's
  fallback-only verification.
* **Translation is not an optional refinement.** Part 07 explicitly
  treats diarization/gender estimation as soft and user-correctable
  ("users may override incorrect predictions") — ADR-0012's graceful
  single-speaker fallback followed directly from that framing.
  Translation carries no such language in part 07; it is the pipeline's
  core value proposition (a job that cannot translate cannot proceed
  toward dubbing). A missing/failed translation provider must be a real,
  retryable stage failure, not a silent degrade.

---

## Decision

**Schema extension**: add `translations.segment_id` (`UUID`, `NOT NULL`,
`restrict_foreign_key("transcript_segments.id")`) via a new Alembic
migration, plus a unique constraint (`uq_translations_segment_id`) — one
active translation per segment, consistent with Phase 4's naming
convention for uniqueness constraints elsewhere in this schema. `NOT
NULL` rather than nullable: every `Translation` this phase's stage
worker creates always has a segment (no known future need for a
segment-less translation), so the stricter constraint is the more
defensible schema, not a hedge against a use case that doesn't exist.
This is the same category of schema change as ADR-0007's
`last_opened_at` addition — a migration on top of the Phase 4 baseline
when implementation surfaces a real gap the original design didn't
anticipate, not a departure from precedent.

**Provider**: `TranslationProvider` ABC (part 08: `translate`,
`translate_batch`, `supported_languages`, `health_check`) and
`OllamaTranslationProvider` using `httpx` directly against Ollama's
local HTTP API (`/api/generate`, `format: "json"` structured output) —
promoted from a dev-only to a main dependency (already vetted, already
in the lockfile, ships `py.typed`, no new mypy override needed, unlike
`faster-whisper`/`pyannote.audio`). `supported_languages()` returns a
fixed claim (`("km",)` as the only guaranteed target — Khmer dubbing is
this app's entire purpose) rather than a real capability query: a
general-purpose local LLM has no genuine language-capability-discovery
mechanism the way a dedicated MT model would, so a hardcoded claim is
an honest simplification, not a shortcut around real functionality.

**Shipped providers**: Ollama (local) only. Gemini/OpenAI (cloud) are
deferred to Phase 18's secure key storage, the identical reasoning
ADR-0011 already established for Whisper API/Google Speech — not
reopened here, simply repeated.

**Batch translation with per-segment fallback**: `translate_batch`
sends every segment's text in one prompt (JSON array in, JSON array
out) for efficiency — far fewer round trips than one call per segment.
If the model's response fails to parse as valid JSON or the returned
array's length doesn't match the input, the **provider itself** retries
by translating each segment individually (`translate` per text) before
giving up — a single stochastic LLM response failing to format
correctly is exactly the kind of transient issue a differently-shaped
(simpler, one-item) prompt can plausibly recover from, not necessarily a
sign the whole provider is unavailable. Only if even the per-segment
fallback fails does the provider raise.

**Translation prompt** embodies part 07's Stage 10 guidelines directly:
preserve meaning, avoid literal translation, sound natural to Cambodian
listeners, preserve jokes/emotion and proper nouns, respect cultural
context, keep sentence length close to the original, avoid unnecessary
formal register.

**Failure semantics — no graceful fallback**: any provider failure
(Ollama unreachable, model not pulled, malformed output even after the
per-segment retry) raises `TranslationUnavailableError`, which the stage
worker maps to the **existing** `PROVIDER_UNAVAILABLE` code (already
retryable) — the identical mapping ADR-0011 used for Whisper. No new
error code, and — unlike ADR-0012's diarization fallback — **no silent
degrade**: a translation failure is a real stage failure the queue's
retry policy handles, because an untranslated job cannot usefully
proceed. This is a deliberate, explicit divergence from Phase 10's
graceful-fallback posture, justified by part 07's own differing
treatment of the two stages (see Context).

**Model pull is not automatic**: unlike Faster-Whisper's small
first-run Hugging Face download (ADR-0011, deemed fine to happen
silently), an Ollama model can be many gigabytes; the provider does
**not** trigger a pull on a cache miss. A missing model surfaces as
`PROVIDER_UNAVAILABLE` (retryable — a retry succeeds once a human pulls
it, e.g. `ollama pull qwen3:14b`), not a background multi-gigabyte
download a queued job silently triggers.

**Stage semantics**: `TranslationWorker` for `Stage.TRANSLATION` reads
the video's canonical transcript and its segments (Phase 9's "first is
canonical" posture). No transcript (silent video) or zero segments
(VAD found no speech) → stage completes with nothing to do, continuing
the established skip chain — translation has nothing to translate
either way. Otherwise: batch-translate every segment's text into Khmer,
persist one `Translation` row per segment (`source_text` = the
segment's text, `translated_text` = the Khmer result, `provider` =
`"ollama"`, `reviewed=False`). A re-run deletes the transcript's
existing `Translation` rows before inserting the new set — a simple
delete-then-insert in one transaction, **not** the RESTRICT-ordering
dance ADR-0012 needed for speakers: no rows can yet reference
`translations.id` (its only dependent, `tts_outputs`, has no writer
until Phase 13), so there is nothing to unlink first.

**Configuration**: `Settings.ollama_host` (default
`"http://localhost:11434"`) and `Settings.ollama_translation_model`
(default `"qwen3:14b"`, part 23's literal recommendation) — overridable
per environment exactly like Whisper's model/device settings.

**API/frontend**: `GET /transcripts/{id}/translations` (part 20
extension, mirroring the existing `/segments`/`/speakers` sub-resource
pattern) — read-only, no write endpoints (the pipeline is the only
writer, same posture as transcripts/segments/speakers).
`transcript:get-translations` IPC proxy; the existing read-only
transcript viewer (ADR-0011/ADR-0012) shows each segment's Khmer
translation alongside its original text — still no editing (the
`reviewed`/`glossary_version` columns already anticipate a review
workflow, but building it is a later phase's concern, consistent with
every prior phase's "read-only view now, editing later" posture).

**Testing**: the provider's HTTP calls are made through an injectable
HTTP client/transport (mirroring `httpx`'s own testing seams — e.g. an
injected `httpx.Client`/`httpx.MockTransport` or an injectable request
function, whichever is cleanest — so no test ever makes a real network
call to Ollama). Real end-to-end translation happens in this phase's
live check, using the Ollama instance genuinely available in this
environment (overriding `ollama_translation_model` to a smaller,
already-pulled model rather than requiring a fresh multi-gigabyte pull
for the check, the same override-for-the-live-check-only posture
Phase 9 used for `whisper_model=tiny`).

---

## Alternatives Considered

Inferring segment linkage from `Translation` list order matching
segment order (no schema change) — rejected: implicit, fragile if
counts ever diverge (a provider that merges or splits segments would
silently corrupt the mapping with no way to detect it), and this
project has an established, precedented path (a migration) for exactly
this situation.

A graceful "leave segments untranslated" fallback mirroring ADR-0012 —
rejected: part 07 draws a real distinction between diarization (soft,
correctable) and translation (the pipeline's core purpose); an
untranslated job has nothing meaningful to hand to the TTS/rendering
phases downstream, so failing loudly and retryably is the honest
behavior, not a silent gap the user won't notice until much later.

Auto-pulling a missing Ollama model — rejected: unlike Whisper's
few-GB-at-most download, Ollama models can be many times larger; a
background multi-gigabyte pull triggered invisibly by a queued job is a
worse surprise than a clear, retryable "provider unavailable" the user
can act on (pull the model, then retry).

The official `ollama` PyPI client instead of raw `httpx` — rejected:
`httpx` is already a vetted, lockfile-present dependency (previously
dev-only) with full type stubs; adding a second HTTP-adjacent dependency
for a single REST endpoint isn't justified, and hand-rolling the request
keeps full control over the structured-output prompt contract.

---

## Consequences

Benefits

The segment-level schema extension unblocks every phase downstream that
needs to place translated/dubbed content back at its original timing —
solving it now (with a precedented migration) is cheaper than
discovering the same gap mid-way through a later phase.

This phase's live check can, for the first time since Phase 8, verify
real AI inference against a fully local, already-available service with
no missing precondition — the strongest verification posture available
in this environment.

Risks

`qwen3:14b` (the shipped default) is not necessarily pulled in every
environment; first-run translation requires the user (or an operator)
to `ollama pull` it first — the provider does not do this automatically
(deliberately, see Decision).

Translation quality against real Khmer output is unverified by
automated tests (translation quality is not mechanically checkable);
part 07's prompt guidelines are followed but not benchmarked here —
flag if quality issues surface once real content flows.

The batch-then-per-segment-fallback strategy adds latency on the
(hopefully rare) path where the initial batched call doesn't parse —
accepted, since correctness matters more than shaving a retry's latency
for what should be an infrequent case.

---

## Migration Strategy

A new Alembic migration adds `translations.segment_id` (`NOT NULL`) and
its unique constraint on top of the Phase 4 baseline. No existing
`Translation` rows exist in any real database yet (Phase 11 is the
first phase to write to this table), so the column can be added `NOT
NULL` directly with no backfill step required.

---

## Related Documents

07 AI Pipeline

08 Provider System

19 Database ERD & Schema Specification

20 API & IPC Specification

23 AI Model Benchmark Guide

ADR-0007 (precedent for a post-baseline schema-adding migration)

ADR-0011 (the sibling provider pattern this ADR reuses for lazy
configuration and error-code mapping)

ADR-0012 (the diarization fallback posture this ADR deliberately
diverges from, and why)

---

# ADR-0014

Title

Khmer Refinement: In-Stage Second Pass, Graceful Degrade, and Deferred
Phrase Caching

Date

2026-07-08

Status

Accepted

---

## Context

Phase 12 covers part 07's Stage 11 (Khmer Refinement: grammar
correction, consistent terminology, pronunciation improvements, brand
name preservation, "cache repeated phrases"). Two real gaps surfaced
before any code was written:

* **ADR-0008's canonical `STAGE_ORDER` has no `khmer_refinement`
  entry.** The nine canonical stages are `validate`, `extract_audio`,
  `speech_recognition`, `speaker_detection`, `translation`, `tts`,
  `audio_alignment`, `rendering`, `export` — refinement is simply
  absent. This is the same situation ADR-0011 (VAD/language detection)
  and ADR-0012 (implicitly, by not adding a stage for gender estimation
  either) already resolved by folding a part-07 pipeline step into an
  adjacent ADR-0008 stage rather than reopening the vocabulary.
* **Part 19's `cache_entries` table has no payload column.** It stores
  `cache_key`, `cache_type`, `provider`, `checksum`, `expires_at` — but
  nothing that could hold an actual cached result. As built, this table
  can only record that some computation happened, not reuse its
  output. "Cache repeated phrases" cannot be implemented against this
  schema as it stands; it would need its own migration (a payload
  column, size/format decisions, invalidation policy) — a materially
  separate piece of scope from grammar/terminology/style refinement
  itself.
* Part 08 (Provider System) never lists a distinct "refinement"
  category, and part 23 recommends the *same* providers for
  refinement as for translation (Gemini/OpenAI/Qwen 3) — refinement is
  architecturally a second LLM pass over the same text, not a new kind
  of AI capability needing its own provider abstraction.

---

## Decision

**No new stage, no new provider category**: Khmer Refinement folds
into the existing `Stage.TRANSLATION` as an in-stage second pass —
`TranslationWorker` translates every segment's text, then refines the
translated Khmer text, and persists only the final (refined) result as
`Translation.translated_text`. This mirrors ADR-0011's VAD/language
fold-in exactly: a part-07 pipeline step lands inside its most adjacent
ADR-0008 stage rather than reopening the canonical vocabulary.
`TranslationProvider` (ADR-0013) gains two new abstract methods,
`refine(text: str) -> str` and `refine_batch(texts: Sequence[str]) ->
tuple[str, ...]`, implemented by `OllamaTranslationProvider` alongside
`translate`/`translate_batch` — same provider, same category, a second
capability on the existing interface.

**No raw-vs-refined tracking**: `Translation.translated_text` always
holds the final, refined text; the pre-refinement machine-translation
output is not separately persisted anywhere. Part 07 names no
comparison/diff view, and IMPLEMENTATION_SPEC's Definition of Done is
simply "Readable Khmer output" — a single final-text column already
satisfies that. Adding a second column to preserve an intermediate
value nothing currently reads would be speculative.

**Refinement prompt** embodies part 07's Stage 11 tasks directly:
correct grammar, normalize and keep terminology consistent across
segments, improve natural pronunciation/phrasing, preserve brand names
and proper nouns unchanged.

**Failure semantics — graceful degrade, diverging again from ADR-0013's
translation-failure posture, for a reasoned distinction**: if
`refine_batch`/`refine` fails (the same `TranslationUnavailableError`
category ADR-0013 already defined, reused rather than duplicated), the
stage does **not** fail. It logs a warning and persists the
**unrefined** machine translation as `translated_text` instead,
completing normally. This is the opposite of ADR-0013's translation
failure posture, and deliberately so: a translation failure leaves
nothing usable (there is no fallback text to dub), so ADR-0013 made it
a hard, retryable stage failure. A *refinement* failure, by contrast,
still leaves a perfectly usable asset on the table — the raw
translation IMPLEMENTATION_SPEC's own Phase 8 (Translation) Definition
of Done already accepted as sufficient ("Natural Khmer translation
produced") before refinement ever existed as a later phase. Failing the
whole stage over a step whose entire purpose is incremental polish
would throw away a good result to chase a better one; degrading to the
unrefined version and moving on is the more defensible behavior. Same
reasoning as a single speaker's gender-estimation failure degrading to
`unknown` in ADR-0012 rather than failing the whole
`speaker_detection` stage — a per-step enhancement failing degrades
that step's contribution, not the whole stage's success.

**Batch-then-per-segment fallback reused**: `refine_batch` gets the
identical internal recovery ADR-0013 already built for
`translate_batch` — a malformed/size-mismatched batch response falls
back to refining each text individually before giving up on that
step's refinement (which, per the paragraph above, degrades to
unrefined for the affected segment(s) rather than failing the stage).

**Configuration**: `Settings.ollama_refinement_model` (default
`"qwen3:14b"`, matching `ollama_translation_model`'s default since part
23 recommends the same model family) — a distinct setting from the
translation model so the two steps can be tuned independently later
(e.g., a faster/cheaper model for translation, a stronger one for
refinement) even though they share one default today and one
`OllamaTranslationProvider` instance/host.

**Phrase caching is explicitly deferred, not built this phase**: part
07's "cache repeated phrases" cannot be implemented against the
existing `cache_entries` schema (no payload column — see Context), and
building real caching now would mean designing and migrating a payload
column, a size/format policy, and an invalidation strategy — a
materially separate scope from grammar/terminology/style refinement.
This is explicitly a performance optimization (ROADMAP.md names Phase
19, Performance Optimization, as its own later milestone) — deferred
there, not silently dropped. Flagged as a known schema gap for whoever
picks up that phase.

**API/frontend**: no new endpoints. `Translation.translated_text`
already carries the (now refined) Khmer text through the existing
`GET /transcripts/{id}/translations` (ADR-0013) and the existing
read-only transcript viewer — both already display exactly this field,
so refinement is invisible at the API/frontend layer by design: it
improves the content of an existing field, it does not add a new one.

**Testing**: `refine`/`refine_batch` tested identically to
`translate`/`translate_batch` (ADR-0013's injectable-transport pattern,
no test ever makes a real network call). `TranslationWorker`'s new
graceful-degrade branch is tested directly: a fake provider whose
`refine_batch` raises must still result in a `COMPLETED` stage with the
unrefined text persisted.

---

## Alternatives Considered

Adding a `khmer_refinement` stage to ADR-0008's `STAGE_ORDER` —
rejected: reopens a settled canonical vocabulary for a step that fits
cleanly inside an adjacent existing stage, the same reasoning ADR-0011
already applied.

A dedicated `RefinementProvider` category — rejected: part 08 lists no
such category, and part 23's identical provider recommendations for
translation and refinement confirm this is the same capability
category applied twice, not two capabilities.

Persisting both the raw and refined translation (two columns, or a
`raw_translated_text` field) — rejected: nothing in part 07 or the
existing read API needs to compare the two; the single final-text
column already satisfies the stated Definition of Done.

Making a refinement failure a hard stage failure (matching ADR-0013) —
rejected: see Decision — a refinement failure still leaves a usable,
already-validated-sufficient translation on the table; failing the
whole stage over a purely incremental improvement is a worse outcome
than degrading gracefully.

Building phrase caching now (adding a payload column and reusing
`cache_entries`) — rejected: a materially separate scope (schema
migration, format/size/invalidation design) from what this phase's
actual Definition of Done requires ("Readable Khmer output"); Phase 19
(Performance Optimization) is the roadmap's dedicated home for this
class of work.

---

## Consequences

Benefits

Refinement lands as a small, additive extension to already-built Phase
11 infrastructure (`TranslationWorker`, `OllamaTranslationProvider`) —
no new stage, no new provider category, no new API surface.

The graceful-degrade posture means a flaky or temporarily unavailable
refinement pass never regresses a job that would otherwise complete
with a perfectly usable (if less polished) translation.

Risks

`cache_entries` cannot yet cache anything (no payload column) — this
gap will surface again whenever any phase actually tries to use it
(Phase 19 at the latest); flagged here so it isn't rediscovered from
scratch.

Refinement quality, like translation quality (ADR-0013's own Risk), is
not mechanically verifiable by automated tests — flag if quality
issues surface once real content flows.

Sharing one `OllamaTranslationProvider` instance for both translation
and refinement means both steps compete for the same local model
server's throughput within one stage run; acceptable at today's scale,
revisit only if measured as a real bottleneck.

---

## Migration Strategy

None. `Translation.translated_text` already exists (Phase 4/ADR-0013)
and requires no schema change — refinement changes what value is
written to it, not the schema. `Settings.ollama_refinement_model` has a
default, so no environment change is required.

---

## Related Documents

07 AI Pipeline

08 Provider System

19 Database ERD & Schema Specification

23 AI Model Benchmark Guide

ADR-0011 (the VAD/language-detection fold-in precedent this ADR
follows for the stage-vocabulary question)

ADR-0012 (the per-step-degrade-without-failing-the-stage precedent
this ADR follows for gender estimation, now applied to refinement)

ADR-0013 (the sibling provider this ADR extends, and the
translation-failure posture this ADR deliberately diverges from, with
reasoning)

---

# ADR-0015

Title

Text-to-Speech: MMS-TTS Khmer Provider, Non-Commercial License Risk, and
Deferred Voice Selection

Date

2026-07-08

Status

Accepted

---

## Context

Phase 13 covers part 07's Stage 12 (Voice Selection) and Stage 13 (Khmer
Speech Synthesis). `Stage.TTS` is already a canonical ADR-0008 entry —
no stage-vocabulary fold-in question this time, unlike Phases 9/10/12.

Before writing any code, a materially more serious gap surfaced than
Phase 10's Pyannote token issue, verified directly rather than assumed:

* **Part 23's recommended local provider, XTTS v2, does not officially
  support Khmer.** Its trained language list is 17 languages (en, es,
  fr, de, it, pt, pl, tr, ru, nl, cs, ar, zh, ja, hu, ko, hi) — Khmer is
  absent. XTTS's only route to Khmer output is zero-shot cross-lingual
  voice cloning outside its trained phoneme set — an unverified-quality
  workaround, not a supported feature.
* `espeak-ng` (already present in this environment as a library since
  Phase 9) was checked too: its installed dictionary set has no `km`
  (Khmer) entry either.
* This is a fundamentally different situation from ADR-0012's Pyannote
  gap: that was "the right tool exists but needs a credential I don't
  have"; this is "the recommended local tool may not linguistically
  support the target language at all."

This was surfaced to the user (not decided unilaterally), who then
asked for further options. Research into `coqui-tts`'s (XTTS's PyPI
package) own dependency tree surfaced a better-fitting alternative:
**Meta's MMS (Massively Multilingual Speech) project ships
`facebook/mms-tts-khm`** — a VITS-architecture model on Hugging Face,
loadable via the already-`transformers`-compatible stack, genuinely
*trained* on Khmer (not a cross-lingual workaround). Verified directly
(model config, Hugging Face API): `sampling_rate: 16000`,
`num_speakers: 1` (a single voice, no built-in voice cloning), license
`CC-BY-NC-4.0` (non-commercial only). This tradeoff — correct
pronunciation vs. a non-commercial license and no per-speaker voice
variety — was also surfaced to the user, who chose MMS-TTS as the
primary/sole provider, accepting the license risk.

---

## Decision

**Provider**: `TTSProvider` ABC (part 08: `synthesize`/`list_voices`/
`preview`, adapted — see below) and `MmsTtsProvider` wrapping
`transformers.VitsModel`/`AutoTokenizer` loaded from
`facebook/mms-tts-khm`. `transformers` becomes a new pinned dependency
(verified: no version conflict with the existing `faster-whisper`/
`pyannote.audio` pins on `tokenizers`/`huggingface-hub`; a materially
lighter addition than XTTS's own `coqui-tts` package would have been —
no `librosa`/`numba`/`tensorboard`/`matplotlib` pulled in). Lazy
lock-guarded model load exactly like `FasterWhisperProvider`/
`PyannoteDiarizationProvider` (asyncio.to_thread, injectable model
factory so no test loads a real ~145 MB model), with the same
CUDA→CPU fallback posture ADR-0011 established (this environment has
CUDA available; the fallback exists for environments that don't).

**License risk — documented prominently, not silently accepted**:
`facebook/mms-tts-khm` is licensed CC-BY-NC-4.0. This is a real,
project-level constraint, not merely a technical one: shipping this as
the *default* TTS provider means a commercial release of KhmerDub
Studio cannot rely on it as configured without either a different
license arrangement with Meta/the model's rights holder or replacing
the default model before a commercial launch. This was explicitly
surfaced to and accepted by the user for the current (non-commercial)
phase of the project; part 15's "Review license compatibility"
principle is satisfied by writing this decision down here rather than
letting it go unrecorded. Flagged again in Risks and in project memory
so it resurfaces before any commercial-release decision.

**Voice Selection (Stage 12) is not meaningfully built this phase**:
MMS-TTS Khmer has exactly one voice (`num_speakers: 1`) — there is
nothing to *select* among voices yet. `VoiceAssignment` (Phase 4
schema, already fully repository-ready) is **not written to this
phase**: with one voice, populating a per-speaker assignment row would
only ever record the same choice for every speaker, which is not a
real selection. This is deferred until either XTTS-style voice cloning
or additional distinct Khmer voices become available — the same
narrower-than-aspirational-spec posture Phase 6 WP-4 already
established for the Queue View's columns and Phase 8 for preview-strip
thumbnails. Per-speaker variation is still achievable today via VITS's
own `noise_scale`/`length_scale` inference parameters (pitch/speed-like
knobs `VoiceAssignment.pitch`/`speed` already anticipate), but wiring
per-speaker pitch/speed tuning is also deferred — this phase ships one
correctly-pronounced voice for every segment, nothing more.

**Synthesis is per-segment, not batched**: unlike `translate_batch`'s
one-JSON-array-in/out shape, VITS inference operates on one text input
per forward pass with no batching benefit across the highly variable
segment lengths this pipeline produces. `TTSProvider.synthesize(text:
str) -> SynthesizedAudio` (a frozen dataclass carrying raw PCM samples
+ sample rate) is called once per segment; there is no
`synthesize_batch`.

**Failure semantics — no graceful degrade, matching ADR-0013's
translation posture, not ADR-0012's diarization posture**: any
`TtsUnavailableError` (model load/inference failure, mirroring the
naming convention of `ModelUnavailableError`/`DiarizationUnavailableError`/
`TranslationUnavailableError`) is a real, retryable
`PROVIDER_UNAVAILABLE` stage failure with nothing persisted from the
run. A job missing even one segment's audio cannot be usefully dubbed
— the same reasoning ADR-0013 already applied to translation, not
diarization's "still leaves something usable" framing. A single
segment's synthesis failure aborts the whole stage atomically (all
`TtsOutput` rows for the run persist together in one transaction, or
none do), consistent with `TranslationWorker`'s existing
all-or-nothing persistence.

**Stage semantics**: `TtsWorker` for `Stage.TTS` reads the video's
canonical transcript, its segments, and each segment's `Translation`
(Phase 11/12's final, refined Khmer text — the input to synthesis is
`Translation.translated_text`, never `TranscriptSegment.text`, the
English original). No transcript, zero segments, or zero translations
(translation stage hasn't run, or found nothing to translate) all
complete the stage normally with nothing to synthesize, continuing the
established skip chain. For each segment's translation, synthesize
audio, write it to `<data_directory>/media/<video_id>/tts/<segment_id>.wav`
(extending ADR-0010's established per-video media directory
convention), compute its checksum via the existing ADR-0009
`compute_sha256` helper (reused, not reinvented), and persist one
`TtsOutput` row (`translation_id`, `audio_path`, `duration_ms`,
`checksum`). A re-run deletes the transcript's existing `TtsOutput`
rows (via their `Translation` parents) before inserting the new set —
simple delete-then-insert, since nothing yet references `tts_outputs.id`
(no Timing Alignment/Rendering writer exists until later phases).

**API/frontend**: `GET /transcripts/{id}/tts-outputs` (part 20
extension, mirroring the `/segments`/`/speakers`/`/translations`
sub-resource pattern) returns each output's `id`, `segment_id`,
`duration_ms`, and a uniform base64 `content_base64` of the raw WAV
bytes — the identical delivery mechanism ADR-0010 already established
for video assets (one field, no per-type branching, decoded
client-side). `transcript:get-tts-outputs` IPC proxy; the existing
read-only transcript/segment viewer gains a small inline audio player
(a native `<audio>` element fed a `data:audio/wav;base64,...` URL) per
segment that has a synthesized output — still read-only, no
re-synthesis/voice-editing UI (a later-phase concern, consistent with
every prior transcript-viewer extension).

**Testing**: the model is loaded through an injectable factory
(identical posture to `FasterWhisperProvider`); no test ever downloads
or runs the real ~145 MB `facebook/mms-tts-khm` checkpoint. Real
end-to-end synthesis happens only in this phase's live check.

---

## Alternatives Considered

Shipping XTTS with cross-lingual voice cloning as originally proposed —
considered, initially chosen, then revisited once MMS-TTS's existence
and Khmer-native training was discovered; not chosen in the end, in
favor of correct pronunciation over voice-cloning flexibility for a
single-voice v1. The `TTSProvider` abstraction is shaped so XTTS (or
any cloning-capable engine) is a straightforward second implementation
later if per-speaker voice variety becomes a real priority.

Supporting both engines from day one (MMS-TTS default, XTTS
selectable) — considered and offered; not chosen, in favor of shipping
one correct, working provider now rather than two, one of which (XTTS)
has unverified Khmer output quality.

Building real Voice Selection (populating `VoiceAssignment`) against a
single-voice model — rejected: recording "the only available choice"
per speaker is not a real selection and would be dead-weight
persistence with no observable effect until a second voice exists.

Batching synthesis calls (mirroring `translate_batch`) — rejected:
VITS inference has no meaningful batching benefit across variable-length
segment texts the way one JSON-array LLM call does; per-segment calls
are simpler and no slower in practice for this architecture.

A graceful degrade for TTS failures (mirroring ADR-0012) — rejected:
same reasoning as ADR-0013's translation-failure posture — an
incomplete dub (missing even one segment's audio) is not a usable
result, unlike diarization's soft, correctable framing.

---

## Consequences

Benefits

Correct Khmer pronunciation from a model actually trained on the
language, rather than gambling on XTTS's cross-lingual cloning quality
for the studio's core linguistic output.

A materially lighter dependency addition than XTTS/coqui-tts would
have required (`transformers` alone vs. `coqui-tts`'s ~40-package
tree), verified via a real dry-run install before committing.

Risks

**The default TTS provider is licensed CC-BY-NC-4.0 (non-commercial).**
This must be resolved (a different license arrangement, or replacing
the default model) before any commercial release of KhmerDub Studio —
flagged here, in TASKS.md Risks, and in project memory so it cannot be
silently forgotten by the time that decision matters.

No per-speaker voice distinction exists yet — every dubbed line uses
the same single voice regardless of which diarized speaker said it
(Phase 10's speaker work has no audible effect until multi-voice
support is added).

MMS-TTS quality on real Cambodian dialogue content is unverified by
automated tests (not mechanically checkable, same posture as
translation/refinement quality) — benchmark once real content flows.

---

## Migration Strategy

None. `tts_outputs`/`voice_assignments` tables, entities, and
repository methods already exist unchanged from Phase 4.
`Settings.mms_tts_model`/`mms_tts_device` have defaults, so no
environment change is required.

---

## Related Documents

07 AI Pipeline

08 Provider System

15 Security & Performance (license-compatibility review)

19 Database ERD & Schema Specification

20 API & IPC Specification

23 AI Model Benchmark Guide

ADR-0009 (the `compute_sha256` helper reused here)

ADR-0010 (the per-video media directory and base64 asset-delivery
conventions this ADR extends)

ADR-0011 (the lazy-load/injectable-factory provider testing pattern
reused here)

ADR-0012 (the diarization graceful-degrade posture this ADR does NOT
follow, with reasoning)

ADR-0013 (the translation hard-failure posture this ADR does follow)

---

# ADR-0016

Title

Rendering Pipeline: Khmer-Only Dub Mix, NVENC-with-Fallback MP4
Encode, and Render-Job Replacement

Date

2026-07-10

Status

Accepted

---

## Context

Phase 16 replaces `Stage.RENDERING` (the 8th of ADR-0008's 9 canonical
stages, a `NoOpStageWorker` since Phase 6) with a real worker. Scope
comes from IMPLEMENTATION_SPEC.md's Rendering phase ("Audio mixing,
Subtitle rendering, NVENC encoding"; DoD "Playable MP4 exported"),
part 07 Stages 15–16 (Audio Mixing, Rendering), part 09 (Rendering /
Rendering Queue / Quality Validation), part 22 (Audio Mixing, Video
Encoding, presets), and `docs/specifications/rendering/ffmpeg.md`
(the authoritative rendering spec: -16 LUFS loudness target, encoder
detection, preset set, validation checklist, temp-file policy).

Environment and schema were verified directly before this ADR was
written (the practice that has paid off in Phases 11/12/13):

* `ffmpeg` here has `h264_nvenc`, `hevc_nvenc`, `av1_nvenc`, `libx264`,
  `libx265`, and `aac` encoders, and the `adelay`/`amix`/`loudnorm`/
  `anullsrc` filters the mix needs. A real NVIDIA RTX 4070 Laptop GPU
  (the rendering spec's own named target hardware) is present — unlike
  Phase 10's Pyannote token gap and Phase 13's XTTS language gap, this
  phase's recommended tool is genuinely available and live-verifiable,
  so no user tradeoff decision is needed and none was requested.
* The `render_jobs` table (part 19), the `RenderJob` domain entity, and
  `JobRepository.save_render_job`/`list_render_jobs` have existed since
  Phase 4 with nothing writing to them — this phase is their first real
  writer. No schema migration is needed; the only repository extension
  is a narrow delete (below).
* Upstream artifacts this stage consumes all exist: `videos.source_path`
  and `videos.duration_ms` (Phase 7), per-segment `TtsOutput` rows
  (Phase 13) whose audio Phase 15's alignment stage refines in place
  under `media/<video_id>/audio_alignment/`.

---

## Decision

**Stage fold-in — ADR-0008 is not reopened.** Audio mixing (part 07
Stage 15), loudness normalization, video encoding (Stage 16), and
output validation (part of Stage 17's checklist) all fold into the one
canonical `Stage.RENDERING`, the same fold-in posture as ADR-0011 (VAD)
and ADR-0014 (refinement). **Subtitle generation is explicitly NOT in
this phase**: the rendering spec's pipeline diagram places "Subtitle
Generation" between mixing and encoding, but subtitle *files*
(SRT/VTT) are export-stage deliverables (IMPLEMENTATION_SPEC's Export
phase) and burned-in subtitles are not required for a "playable MP4."
Note a real roadmap gap discovered while writing this ADR: ROADMAP.md
v2.0 names no Export phase at all (its 17–24 run Asset Management →
Release Candidate), so ADR-0008's 9th stage (`export`) and
IMPLEMENTATION_SPEC's export formats currently have no named owning
phase — flagged in TASKS.md Risks so it is resolved when Phase 17 is
planned, not rediscovered.
Deferring them keeps this phase's delivered scope honest without
renaming anything — the same narrower-than-aspirational-spec posture as
Phase 6's queue columns and Phase 13's voice selection.

**Mixing — Khmer voice only, v1.** The dub track is assembled from each
segment's *current* `TtsOutput` audio (post-alignment): each WAV is
placed at its segment's `start_ms` via `adelay`, all segments are mixed
over a silent `anullsrc` base lasting the video's `duration_ms` with
`amix` (input normalization disabled so amix's default per-input
attenuation doesn't silence quiet segments), then `loudnorm` normalizes
to the spec's -16 LUFS. Output: one intermediate 48 kHz WAV (part 07:
"48 kHz retained for final rendering"). Overlapping segments (possible,
because Phase 15 never truncates overflow) simply mix — no truncation
here either. The spec's other modes ("Khmer + background audio",
"Original audio only", ducking) are deferred: background-audio modes
require source separation, which does not exist anywhere in the
project yet.

**Encoding — always re-encode, `h264_nvenc` preferred, `libx264`
fallback, MP4 only.** Encoder availability is detected at first use by
actually running a tiny test encode (an encoder listed by
`ffmpeg -encoders` can still fail at runtime without a usable driver),
cached per process. The worker falls back to `libx264` automatically if
the NVENC probe or the NVENC encode itself fails — so a transient GPU
problem degrades to a slower CPU encode rather than a failed stage.
Audio is AAC 48 kHz. Container is MP4 only; MOV/MKV belong to the
future export-stage phase. Source resolution and frame rate are
preserved; no scaling options this phase (the export stage owns
optional resolutions).
The four spec presets (`draft`, `standard`, `high_quality`,
`archival`) ship as an encoder-parameter map with `standard` as the
stage's default; wiring preset choice to user-facing Settings is the
Settings phase's job, not this one's.

**Persistence — replacement, all-or-nothing.** On success the worker
deletes the job's previous render rows via a new, deliberately narrow
`JobRepository.delete_render_jobs_for_job` (the same narrow-delete
posture as Phase 13's `delete_tts_outputs_for_transcript`) and inserts
one `RenderJob` row: the encoder actually used, the preset, the output
path (`media/<video_id>/rendering/<job_id>.mp4`), `completed=True`,
and the encode's wall-clock `render_duration_ms`. On any failure
nothing is persisted (ADR-0013/0015's posture, not ADR-0012's): a
failed render leaves no usable artifact, so there is nothing worth a
row. Intermediate files are removed on success and preserved on
failure for diagnostics, per the rendering spec's cleanup policy.

**Failure and skip semantics.** Failures report part 20's registered
`RENDER_FAILED` code, added explicitly to the retry policy's
non-retryable set: with the NVENC→libx264 fallback absorbing transient
GPU trouble inside the worker, what remains (bad media, filter/encode
errors, validation failures) is deterministic and not worth an
automatic retry loop. A missing source video file reports the existing
`SOURCE_FILE_MISSING`. Skip conditions continue the established chain:
no transcript, zero segments, or zero segments with a `TtsOutput` →
the stage completes as a logged no-op. A segment *without* a
`TtsOutput` while others have one is logged and omitted from the mix
(tolerating upstream graceful degrade), not a failure.

**Validation before completion.** After encoding, the worker ffprobes
its own output and requires: readable container, at least one video
and one audio stream, and duration within ±1000 ms of the source
video's duration. Anything else fails the stage as `RENDER_FAILED` —
the rendering spec's "Reject invalid outputs."

**Progress and events.** `report_progress` emits coarse milestones
(mix complete, encode complete, validated); parsing ffmpeg's
`-progress` stream for frame/ETA granularity is deferred with part
09's other transient render-queue fields (Phase 6 WP-4's precedent).
Part 20's `render.completed` SSE event is also deferred to the future
export-stage phase: `StageContext` deliberately has no event-bus seam,
the generic `queue.updated`/`progress.updated` events already notify
the UI of stage completion, and no UI consumes a render-specific event
yet.

**Read API and frontend surface.** `GET /jobs/{job_id}/render-jobs`
returns the job's render records (encoder, preset, output path,
completed, duration) — metadata only, NOT ADR-0010's base64 asset
convention: a rendered MP4 is orders of magnitude too large to ship
base64 over IPC, and the point of exposing it is that the user can
find the file on disk. `output_path` is an application-managed path
under the app's own data directory, not a user-personal path, so
returning it does not conflict with part 15's no-user-paths logging
posture. The existing `JOB_NOT_FOUND` covers the error case. A minimal
IPC data proxy plus a Queue-page extension shows a completed job's
render output; richer export UX (destination choice, reveal-in-folder,
format pickers) belongs to the future export-stage phase.

---

## Alternatives Considered

* **Stream-copy the video track (`-c:v copy`) instead of re-encoding**
  — rejected for v1 despite part 22's "avoid unnecessary transcoding":
  the phase's named deliverable is NVENC encoding, the authoritative
  rendering spec unconditionally specifies encoder detection and
  presets, `render_jobs.encoder` expects a real encoder, and stream
  copy silently breaks for inputs whose codecs MP4 cannot carry.
  Revisit as a fast path in Phase 19 (Performance Optimization).
* **Graceful per-segment degrade (ADR-0012 posture)** — rejected: a
  render is one indivisible artifact; there is no meaningful "partial
  MP4." The all-or-nothing posture matches translation (ADR-0013) and
  TTS (ADR-0015).
* **Append-only render history** — rejected: every other stage's re-run
  posture is replacement (one canonical current artifact set per job),
  and the deterministic output path would leave stale rows pointing at
  an overwritten file.
* **Classifying `RENDER_FAILED` as retryable** — rejected: the
  in-worker NVENC→libx264 fallback already absorbs the transient class;
  retrying deterministic failures would loop uselessly (the same
  safety reasoning the retry policy's unrecognized-code default
  records).
* **Building `render.completed` SSE emission now** — rejected (YAGNI):
  requires expanding the `StageContext` worker contract for an event
  nothing consumes yet.

---

## Migration

None. No schema change; `render_jobs` has been in place since Phase 4.
The stage registry swaps the no-op for the real worker exactly as
Phases 8–15 did.

---

## Risks

* Long videos mean long encodes; the ffmpeg wrapper must scale its
  subprocess timeout with video duration rather than reusing the short
  fixed timeouts of the existing wrappers.
* NVENC output quality/size differs from libx264 at the same preset —
  acceptable for v1; presets are named tiers, not bitrate contracts.
* `amix` with many inputs plus `filter_complex` on the command line can
  exceed argv limits on very long transcripts — the wrapper must use
  `-filter_complex_script` (a file) from the start.
* The dubbed MP4 has no original audio at all (Khmer-only mode) —
  correct per spec for v1, but users may expect background sound;
  revisit when source separation lands.

---

## Related Documents

07 AI Pipeline (Stages 15–17)

09 Video Processing

19 Database ERD & Schema Specification (`render_jobs`)

20 API & IPC Specification (`RENDER_FAILED`, `render.completed`)

22 FFmpeg Cookbook

docs/specifications/rendering/ffmpeg.md (authoritative rendering spec)

ADR-0008 (canonical stage vocabulary, not reopened)

ADR-0010 (per-video media directory convention; base64 convention
deliberately NOT reused here, with reasoning)

ADR-0013 / ADR-0015 (the all-or-nothing failure posture this ADR
follows)

ADR-0012 (the graceful-degrade posture this ADR does NOT follow, with
reasoning)

---

# ADR-0017

Title

Asset Management: Project Thumbnails, Derived-Media Cleanup, and the
Deferred Preview Strips

Date

2026-07-10

Status

Accepted

---

## Context

Phase 17 is named "Asset Management" by ROADMAP.md v2.0 — a phase with
no IMPLEMENTATION_SPEC counterpart (its older numbering jumps
Rendering → Export → Settings) and no handbook section of its own.
Its scope is therefore assembled from the asset work earlier phases
explicitly deferred, verified directly against the code before this
ADR was written:

* **Project thumbnails** — the only work deferred to this phase BY
  NAME: Phase 5 (ADR-0007 era) ruled "`thumbnail_path` is read-only in
  the API; production of thumbnails belongs to a later phase (Asset
  Management)" and the Project Library UI ships with "`thumbnail_path`
  not rendered until Asset Management populates it." Part 09's
  Thumbnail Generation section lists "Project thumbnail" first. The
  column (`projects.thumbnail_path`, nullable) has existed since
  Phase 4; the renderer's project schema already carries
  `thumbnailPath` unrendered.
* **Temporary/derived-media cleanup** — parts 09/22 (Temporary Files):
  "Automatically remove after successful export unless debugging is
  enabled." Concrete accumulated instances, all tracked in TASKS.md
  Low Priority: the original `tts/` WAV orphaned once
  `audio_alignment/` holds the aligned copy (Phase 15, one stale file
  per segment per run); `align_audio`'s intermediate `.stretched.wav`
  orphaned on a rare failure window (Phase 15); Phase 16's dub-mix
  intermediates preserved on failure for diagnostics but never removed
  by a later successful run.
* **Timeline preview strips** (part 22, 10-second intervals) — deferred
  by ADR-0010 "to whichever future phase builds [a real multi-track
  timeline]." No such timeline exists (Phase 14 shipped a translation
  review workflow), so strips would be produced-but-unconsumed assets.
* Schema check: `assets` rows hang off videos (`video_id` FK), so a
  project thumbnail cannot be an `Asset` row — `projects.
  thumbnail_path` is its own column, which is exactly what Phase 4
  provided. No migration is needed anywhere in this phase.
* File-structure check (the Phase 14 lesson, repeated deliberately):
  an empty scaffolded `ExportPage` placeholder exists at
  `frontend/src/pages/export-page.tsx` ("Render and export dubbed
  videos with configurable output settings") — not consumed this
  phase, but recorded here as the natural home of the export surface
  when the user resolves the open no-Export-phase roadmap question
  (ADR-0016).

---

## Decision

**Project thumbnails — reuse, don't regenerate.** A project's
thumbnail is its most recently imported video's existing thumbnail
asset (ADR-0010 already generates one per video at import): no new
ffmpeg work, no new asset files. `import_videos` sets
`projects.thumbnail_path` to the newest video's thumbnail path after a
successful import; `delete_video` recomputes it (newest remaining
video's thumbnail, or NULL when none remain). Thumbnail-generation
failure already degrades gracefully at import (ADR-0010) — a video
without a thumbnail simply doesn't become the project thumbnail
candidate; the assignment falls back to the newest video that has one.

**Thumbnail delivery — a narrow base64 read endpoint.**
`GET /projects/{project_id}/thumbnail` returns the thumbnail's bytes
using ADR-0010's base64 convention (appropriate here, unlike
ADR-0016's MP4 ruling: a 320px JPEG is small). Response: the base64
content + mime type; 404 `PROJECT_NOT_FOUND` for an unknown project;
a project with no thumbnail returns success with null content (not an
error — most projects start that way). One IPC data proxy plus a
Project Library card image (with the existing placeholder as
fallback) completes the surface.

**Derived-media cleanup — conservative, on successful pipeline
completion.** A new `cleanup_derived_media(video_id)` application
helper removes ONLY superseded intermediates under the video's media
directory: `tts/*.wav` files whose segment has a current `TtsOutput`
pointing elsewhere (i.e. superseded by `audio_alignment/` copies),
stray `*.stretched.wav`, and `rendering/*.dub.wav` +
`*.filter_complex` leftovers (failure diagnostics from prior runs).
It NEVER touches files any current database row references
(`TtsOutput.audio_path`, `RenderJob.output_path`, `Asset.file_path`)
— resolved against the live rows at cleanup time, not by pattern.
The rendering worker invokes it after its success persistence (the
last real stage today; the invocation moves to the export stage when
that exists). Failures are logged and swallowed — cleanup is
best-effort maintenance, never a stage failure (the same posture as
`delete_video`'s best-effort directory removal).

**A `Settings.preserve_intermediate_media` flag (default `False`)**
implements part 09's "unless debugging is enabled": when true, the
cleanup pass is skipped entirely. Env-configurable like every other
setting; no UI surface (Settings phase owns that).

**Preview strips stay deferred.** Building part 22's 10-second-interval
strips now would produce assets nothing consumes — the same
narrower-than-aspirational-spec posture as Phase 6's queue columns,
Phase 13's voice selection, and ADR-0016's subtitle deferral. The
`assets` table's `preview` type stays unwritten; the TASKS.md Low
Priority item stays, re-pointed at whichever phase builds a real
timeline.

**No Assets page.** The app's nav has no assets surface and parts
13/21 define none; asset visibility remains per-feature (video
thumbnails in the library, waveforms in the review UI, render outputs
on the Queue page).

---

## Alternatives Considered

* **Generate a dedicated project thumbnail** (compose/copy a distinct
  file per project) — rejected: duplicates bytes already on disk, adds
  an ffmpeg path for zero visual difference, and creates a second
  cleanup obligation.
* **An `Asset` row for the project thumbnail** — rejected: `assets.
  video_id` is NOT NULL by schema; inventing a nullable variant means
  a migration part 19 doesn't call for, when `projects.thumbnail_path`
  already exists precisely for this.
* **Scheduler-level cleanup hook** (queue engine fires cleanup on job
  completion) — rejected for now: touches the Phase 6 engine for
  something one worker can invoke directly; revisit if more stages
  ever need completion hooks.
* **Pattern-based cleanup** (delete by filename convention alone) —
  rejected: a bug in path derivation could delete a live artifact;
  resolving the keep-set from current DB rows makes the delete-set
  provably disjoint from everything referenced.
* **Building preview strips now** — rejected (YAGNI, above).

---

## Migration

None. No schema change; `projects.thumbnail_path` (Phase 4) gets its
first writer, exactly as `render_jobs` did in Phase 16.

---

## Risks

* Cleanup deletes files — the conservative keep-set resolution is the
  safety mechanism, and tests must prove a live-referenced file
  survives every cleanup scenario. A cleanup bug is data loss; this is
  the phase's highest-risk surface and its tests should be reviewed
  accordingly.
* `import_videos` and `delete_video` gain a project-row write —
  keep it inside the existing transaction scope so a thumbnail
  assignment can never half-apply.
* A project thumbnail can go stale if its source video's media
  directory is removed outside `delete_video` — accepted; the read
  endpoint returns null content for an unreadable path rather than
  erroring (same harmless-leak tolerance as ADR-0010).

---

## Related Documents

09 Video Processing (Thumbnail Generation, Temporary Files)

19 Database ERD & Schema Specification (`projects.thumbnail_path`,
`assets`)

20 API & IPC Specification

22 FFmpeg Cookbook (Temporary Files; the deferred preview strips)

ADR-0007 (database-authoritative projects; the phase that deferred
thumbnail production here)

ADR-0010 (per-video thumbnail generation this phase reuses; the base64
convention this endpoint follows; the harmless-leak posture)

ADR-0016 (the open no-Export-phase question; the rendering worker this
phase's cleanup hooks onto)

---

# ADR-0018

Title

Export: Subtitle-Producing Export Stage, On-Demand User Export, and
the `render.completed` Event

Date

2026-07-10

Status

Accepted

---

## Context

Phase 18 — Export was inserted into ROADMAP.md by user decision at
Phase 17 closure (resolving the gap ADR-0016 surfaced). Scope comes
from IMPLEMENTATION_SPEC's Export phase (formats MP4/MOV/MKV/WAV/MP3/
SRT/VTT; DoD "All exports validated"), parts 09/22 (Subtitle
Generation/Export: SRT/VTT/ASS, Original/Khmer/Bilingual), part 21
(Export options; Export Wizard dialog), and everything Phases 16–17
parked on this phase: the `Stage.EXPORT` worker (the LAST remaining
no-op of ADR-0008's 9 stages), part 20's `render.completed` SSE
event, and the export UX (an empty scaffolded `ExportPage` exists).

Verified directly: `assets.asset_type` already permits `'subtitle'`
(Phase 4 check constraint, never yet written); `dialog:
select-export-folder` has existed since Phase 3 with `pickDirectory`
wrapping it; the electron event bridge forwards a WHITELIST of eight
event names — `render.completed` must be added there, not just
emitted; the rendered MP4 (Phase 16) is the sole video artifact and
its dub audio is recoverable from it via `-vn`/`-map 0:a:0` (the
intermediate dub WAV is deleted on success).

---

## Decision

**Two distinct export surfaces — a pipeline stage and a user action.**
The `export` STAGE (automatic, per job) materializes the small,
deterministic artifacts: subtitle files. The user EXPORT (interactive,
via the ExportPage) produces the chosen deliverables into a
user-chosen folder on demand. Heavy containers are NOT pre-produced by
the stage — five video/audio files per job nobody asked for would be
the opposite of part 09's temp-file discipline.

**The `ExportWorker` (replacing the last no-op)**: generates SRT and
VTT subtitle files in all three content modes (original / khmer /
bilingual — six small text files) from the transcript segments and
their current translations, under `media/<video_id>/export/`;
persists each as an `Asset` row (`asset_type='subtitle'`, first
writer of that type) with replacement posture (delete the video's
prior subtitle Asset rows + files, insert the new set — one canonical
set per video, ADR-0016's pattern). Timestamps derive from segment
`start_ms`/`end_ms` (SRT `HH:MM:SS,mmm`, VTT `HH:MM:SS.mmm`).
Validation before completion: non-empty output, monotonically
non-decreasing cues, cue count == segment count. Skip chain: no
transcript / zero segments → logged no-op; a segment without a
translation uses its original text in the khmer/bilingual modes with
a logged warning (graceful degrade — subtitles remain useful).
Failures report a new `EXPORT_FAILED` code (non-retryable —
deterministic text generation), extending the part 20 registry under
the established accepted-extension convention; reusing
`RENDER_FAILED` was rejected since a subtitle-generation failure is
not a render failure. ASS format is deferred (parts 09/22
list it; IMPLEMENTATION_SPEC's canonical format list does not).

**`render.completed` SSE**: emitted by the SCHEDULER (not the worker
— `StageContext` keeps no event-bus seam, preserving ADR-0016's
reasoning) when a job's `export` stage completes successfully, i.e.
when the dubbed deliverable set is fully materialized. Payload
`{"jobId", "videoId"}`. The electron bridge's whitelist and contract
gain the ninth event name; the renderer may consume it later (no UI
obligation this phase beyond existing invalidation).

**User export — `POST /videos/{video_id}/export`**: body
`{destination_path, artifacts}` where artifacts select from: `mp4`
(copy the rendered MP4), `mov`/`mkv` (ffmpeg remux `-c copy` of the
rendered MP4 — no re-encode), `wav`/`mp3` (extract the dub audio from
the rendered MP4), `srt`/`vtt` (copy the stage's subtitle files —
plus a `subtitle_mode` field choosing original/khmer/bilingual,
default khmer). Requires a completed `RenderJob` — a video not yet rendered returns
a recoverable structured error under a new `EXPORT_NOT_READY` code —
and, for subtitle artifacts, the stage's Asset rows.
`destination_path` must be an absolute, existing, writable directory
— part 15 validation, mirroring the video-import path rules; outputs
are named `<video_filename_stem>.<ext>` (subtitles
`<stem>.<mode>.<ext>`). Every produced file is ffprobe/read-back
validated (DoD: "All exports validated"); the response reports
per-artifact success/failure (partial success, ADR-0009's batch
posture). Files written to the user's folder are NOT tracked as
`Asset` rows — they leave the app's management (same reasoning as
ADR-0016's metadata-only read API).

**ExportPage (replacing the placeholder)**: list the project's
render-complete videos, artifact checkboxes + subtitle-mode picker,
output folder via the existing `pickDirectory`/
`dialog:select-export-folder`, per-artifact result display. Part 21's
Resolution/Encoder/Bitrate options are deferred — the export path
never re-encodes in v1 (rendering owns encode parameters); the
"Export Wizard" dialog form and "Recent Exports" (needs persistence
nothing defines) are deferred likewise.

**No schema migration.** `assets` (`'subtitle'`) and the existing
tables cover everything; the narrow delete extension is
`delete_subtitle_assets_for_video` (or reuse of existing asset delete
if one fits — implementer reports).

---

## Alternatives Considered

* **Stage pre-produces all containers (MOV/MKV/WAV/MP3)** — rejected:
  multiplies disk use for artifacts most users never request,
  contradicting the cleanup discipline Phase 17 just built.
* **User export re-encodes to chosen resolution/bitrate** — rejected
  for v1: rendering owns encode parameters; remux + copy keeps export
  fast and deterministic. Revisit with part 21's full option set.
* **`render.completed` emitted from the worker via a StageContext
  seam** — rejected again (ADR-0016's reasoning stands); the
  scheduler already knows stage completion.
* **Tracking user-exported files as Asset rows** — rejected: files in
  a user-chosen folder are outside the app's lifecycle; a row would
  go stale the moment the user moves them.
* **ASS subtitles** — deferred: not in IMPLEMENTATION_SPEC's format
  list; SRT/VTT cover the DoD.

---

## Migration

None. The stage registry swaps the last no-op exactly as Phases 8–16
did; with this phase, ALL NINE ADR-0008 stages are real.

---

## Risks

* Khmer text in SRT/VTT requires UTF-8 without BOM for broad player
  compatibility — encode explicitly, test with real Khmer strings.
* Remuxing MP4→MOV/MKV with `-c copy` can fail for exotic codec
  combinations; the per-artifact partial-success posture absorbs this
  (one artifact fails, others succeed).
* Writing to a user-chosen directory is this phase's user-facing
  filesystem surface — path validation must mirror the import rules
  (absolute, no traversal, writable) and never overwrite silently
  (fail the artifact if the target file exists? No — overwrite is the
  expected export UX; document it in the response).
* The bilingual mode doubles cue text length; long lines are the
  player's problem, not clipped by us (never truncate content).

---

## Related Documents

07 AI Pipeline (Stage 18) / 09 Video Processing / 20 API & IPC
Specification / 21 UI Component Specification / 22 FFmpeg Cookbook

ADR-0008 (stage vocabulary — completed by this phase)

ADR-0009 (partial-success batch posture)

ADR-0016 (render artifact this phase exports; the deferred
`render.completed` now delivered; metadata-only reasoning)

ADR-0017 (cleanup discipline motivating on-demand container
production)

---

# ADR-0019

Title

Settings & Provider Management: Whitelisted DB Overrides Applied at
Startup, Provider Health API, and the Settings Page

Date

2026-07-10

Status

Accepted

---

## Context

Phase 19 (post-insertion numbering) covers IMPLEMENTATION_SPEC's
Settings phase (Providers, Queue, Rendering, Theme, Keyboard
shortcuts; DoD "Settings persist"), part 20's `GET/PATCH /settings`,
`GET /providers`, `GET /providers/health`, `POST /providers/test`,
and `settings:get`/`settings:update` IPC commands, and part 21's
Settings tabs (General/Appearance/Providers/Queue/Rendering/
Advanced).

Verified directly: the Phase 4 `settings` table + repository (scoped
key/value/value_type, upsert semantics) exist with no writer; every
provider already implements `health_check()` (part 08, built in
Phases 9–13) with lazy model loading; the env-based pydantic
`Settings` is process-cached (`get_settings()`) and consumed either
at startup construction (queue engine's RetryPolicy/concurrency) or
lazily by workers — there is no re-read seam mid-process.

---

## Decision

**Whitelisted, typed DB overrides — applied ONCE at startup.** A
settings registry (code, not schema) declares which `Settings` fields
are user-tunable, each with key, type, and validation derived from
the pydantic field: the queue tuning fields (`queue_max_retries`,
`queue_ai_concurrency`, `queue_render_concurrency`), provider model/
device fields (`whisper_model`, `whisper_device`,
`ollama_translation_model`, `ollama_refinement_model`,
`ollama_host`, `mms_tts_model`, `mms_tts_device`),
`preserve_intermediate_media`, and a new frontend-only `ui_theme`
(`light`/`dark`/`system`, default `system`). At backend startup,
global-scope DB rows for whitelisted keys are validated and applied
onto the process-wide `Settings` object BEFORE the engine or any
provider is constructed. Precedence: pydantic defaults < DB override
< environment variable (an explicitly set env var is operator intent
and wins; detected via `Settings.model_fields_set`). Invalid stored
values are logged and skipped, never fatal. **Changed settings take
effect on the next app launch** — the API reports this
(`requires_restart: true` per key) and the UI says so; a live-apply
seam is deferred until something needs it (YAGNI — a desktop app
restarts cheaply).

**API**: `GET /settings` returns every whitelisted key with its
effective value, source (`default`/`database`/`environment`), type,
and `requires_restart`; `PATCH /settings` upserts a partial
`{key: value}` map (global scope only this phase — the repository's
project scope stays dormant until a phase needs per-project
settings), 422 on unknown keys or type-invalid values, writes via the
existing repository upsert. `DELETE`-like reset = PATCH with `null`
(removes the DB row, reverting to default/env).

**Provider API**: `GET /providers` lists the four categories
(speech/diarization/translation/tts) with id/name from the registry's
constructed providers — metadata only, never triggers a model load.
`GET /providers/health` and `POST /providers/test` (body:
`{provider_id}`) run the existing `health_check()`s.
[Corrected during this phase's planning, before implementation: an
earlier draft of this paragraph said health checks "may load models"
— WRONG. Part 18's contract, honored by every existing
implementation, is that a health check must never modify provider
state or force a load; `ProviderHealth.model_loaded` merely REPORTS
warmth. The endpoints are therefore cheap.] Checks still run
on-demand only, never at startup (part 08 says "at startup and on
demand"; startup checks are deliberately skipped — even cheap checks
would add boot latency for information the UI can request when the
Providers tab opens, and the queue already degrades per-provider at
use time).

**Frontend**: the Settings page placeholder becomes real, with part
21's six tabs: General (read-only app/backend info), Appearance
(theme picker — `ui_theme` applied client-side via a `dark` class on
the document root, Tailwind's convention, resolved against the OS
for `system`), Providers (list + health/test buttons + model/device
fields), Queue (retries/concurrency), Rendering
(`preserve_intermediate_media`; the default render preset is NOT yet
tunable — the worker pins `standard` per ADR-0016 and wiring a
preset setting through the render path is deferred with the other
re-encode options), Advanced (raw whitelisted key/value list +
reset). `settings:get`/`settings:update` IPC per part 20, plus
provider data proxies. A visible "takes effect after restart" note
wherever `requires_restart` is true.

**Keyboard shortcuts are deferred AGAIN** (pending since Phase 5):
no shortcut infrastructure exists; menu accelerators remain the
entry points. Deferred to whichever phase builds command-palette/
shortcut infrastructure, not silently dropped.

**Cloud providers and secure key storage are deferred AGAIN — now
explicitly.** ADR-0011/0012/0013 deferred cloud speech/translation
providers and their secure-key-storage prerequisite to "Phase 18"
under the pre-insertion numbering — i.e. THIS phase. They are not
built here: the project's current posture is local-first (every
category has a working local provider), no cloud credentials exist
to store, and secure key storage (Electron `safeStorage` or
equivalent) plus cloud-provider adapters are a full phase of work on
their own. Whitelisting the local providers' model/device settings
covers this phase's "Providers" mandate. Re-deferred to a future
phase (candidates: Plugin System, or a dedicated phase if cloud
support is ever prioritized) — recorded here so the old ADRs' forward
references don't dangle silently. The `huggingface_token` env
setting remains env-only (it IS a secret — deliberately NOT
whitelisted into the DB-backed settings, which store plaintext).

---

## Alternatives Considered

* **Live re-resolution of settings mid-process** — rejected for v1:
  `get_settings()` is cached and consumed at construction time in the
  queue engine; a reactive settings bus is real architecture nothing
  yet requires. Restart-to-apply is honest and cheap on desktop.
* **DB wins over env** — rejected: an explicitly set env var is
  deliberate operator/developer intent (and the only way to recover
  from a bad DB value without deleting rows).
* **Free-form settings API (any key)** — rejected: unvalidated keys
  rot; the whitelist keeps every stored setting typed, validated,
  and actually consumed by something.
* **Startup provider health checks** — rejected: boot latency for
  information the UI can request on demand when the Providers tab
  opens.
* **Per-project settings surface** — deferred: the repository
  supports it; no feature consumes project scope yet.

---

## Migration

None. First writer of the Phase 4 `settings` table (the same
first-writer pattern as `render_jobs` in Phase 16 and
`projects.thumbnail_path` in Phase 17).

---

## Risks

* A bad-but-type-valid stored value (e.g. a nonexistent Ollama model
  name) surfaces at use time as the established provider-unavailable
  behavior, not at PATCH time — the settings API validates types, not
  reachability; the Providers tab's test button is the reachability
  check.
* Startup override application must run before ANYTHING consumes
  `get_settings()` — ordering is load-bearing; a dedicated test must
  pin it.
* `ui_theme` is stored backend-side but consumed only by the
  renderer — acceptable; it keeps one settings store rather than
  inventing a second client-side one.

---

## Related Documents

08 Provider System / 20 API & IPC Specification / 21 UI Component
Specification

ADR-0007 (settings upsert ruling this phase finally exercises)

ADR-0016/0017 (first-writer precedent; the deferred render-preset
setting)

---

# ADR-0020

Title

Performance Optimization: Real GPU/VRAM-Aware Scheduling, Provider
Idle-Unload, Phrase Caching, and a Live System Dashboard

Date

2026-07-11

Status

Accepted

---

## Context

Phase 20 (Performance Optimization) has no IMPLEMENTATION_SPEC
counterpart (the same situation Phase 17 was in) — its source is part
15's "Performance Goals" through "Monitoring" sections plus the
scattered "Performance"/"Performance Guidelines" sections in parts 02,
04, 05, 06, 09, 10, 11, 13, 19, 21, 22. Read in full: these are almost
entirely qualitative guidelines and techniques ("lazy-load models",
"stream large files", "avoid N+1 queries", "virtualize long lists"),
not numeric SLAs — the only quantitative figure anywhere is part 02's
"GPU memory below 8 GB". Scope for this phase is therefore assembled
from concrete, already-real gaps verified directly against the
running code, not invented from the qualitative guidelines alone.

Four gaps, all verified directly before writing this ADR:

**GPU/VRAM scheduling is a dead stub.** `GpuResourceManager` /
`AlwaysAvailableGpuResourceManager`
(`backend/app/application/queue/resource_manager.py`) is a
permissive placeholder whose own docstring already says GPU/VRAM
monitoring is "deferred to the AI pipeline phases" — and a repo-wide
grep confirms it is not even referenced in `scheduler.py`. Only the
render-pipeline slot is gated, on `ResourceManager.check_render_
capacity()` (CPU/RAM/disk via the standard library); the AI slot is
bounded purely by the `queue_ai_concurrency` integer, with zero
GPU/VRAM awareness. Phase 19 (just closed) made this more urgent, not
less: it exposed `queue_ai_concurrency` as a user-tunable setting
(`ge=1`, no upper bound) with no GPU-aware guard behind it.

**Providers never release their models.** Every provider's
`shutdown()` (already correctly implemented since Phases 9–13 — e.g.
`self._model = None` plus a "released" log line) is never called
anywhere outside tests, confirmed by a repo-wide grep for `.shutdown(
)` call sites. Once a provider's model is first loaded — lazily, on
first use — it stays resident in memory/VRAM for the rest of the
backend process's life. Nothing implements part 05/15's own words,
"release GPU memory after each heavy stage": four heavy models
(Whisper, Pyannote, Ollama, MMS-TTS) can end up simultaneously
resident with no mechanism to free any of them.

**The phrase-cache schema gap ADR-0014 flagged is still open.**
`cache_entries` (Phase 4) plus its full domain entity, repository
interface, and SQLite implementation already exist end to end
(`backend/app/{domain,infrastructure}/.../cache.py`) — but the table
has no payload column, so nothing can actually be cached through it.
ADR-0014 named this gap explicitly and deferred it to this phase by
name ("the Phase 4 `cache_entries` table has no payload column so
part 07's 'cache repeated phrases' cannot be built against it as-is
... explicitly deferred to Phase 19, Performance Optimization" — pre-
insertion numbering, this phase).

**A real GPU/VRAM query mechanism is already available at zero new
dependency cost.** `torch` is already installed transitively (via
`pyannote.audio`) — confirmed directly in this environment:
`torch.__version__` is `2.12.1+cu130` and `torch.cuda.is_available()`
is `True` on the target RTX 4070 hardware. `torch.cuda.mem_get_info()`
reports free/total VRAM bytes with no new dependency, mirroring
`StdlibResourceManager`'s own established posture of being
permissive when a metric is unenforceable on a given platform (no
CUDA, no `torch`, or a non-NVIDIA GPU).

`DashboardPage` (`frontend/src/pages/dashboard-page.tsx`) is still the
Phase 2 placeholder, whose own description already promises "system
health" — the natural home for part 15's "Monitoring ... Expose
metrics in the dashboard."

---

## Decision

**WP-1 (backend): real resource monitoring, wired in, plus idle
unload.** A `TorchGpuResourceManager` replaces
`AlwaysAvailableGpuResourceManager`: it reports headroom via
`torch.cuda.mem_get_info()` against a configured minimum-free-VRAM
threshold, and is permissive (matching `StdlibResourceManager`'s
posture) whenever `torch`/CUDA is unavailable. It is wired into
`scheduler.py` to gate BOTH the AI slot (currently ungated) and the
render slot (currently CPU/RAM/disk-only) — a job's pipeline slot
requires GPU headroom in addition to the existing checks. Separately,
an idle-unload mechanism releases a provider's model after its
category has had no stage activity for a configurable idle window,
by calling the provider's own already-correct `shutdown()` — closing
the "release GPU memory after each heavy stage" gap without paying an
eager per-job reload cost (a cold model load is multi-second; unload
only after genuine idle time preserves warm-model reuse across
back-to-back jobs of the same kind). A new `GET /system/metrics`
endpoint reports CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-
latency — part 15's Monitoring list — built on the same resource
manager plus the existing queue-status query.

**WP-2 (backend): phrase caching.** An additive Alembic migration adds
a nullable `payload` column to `cache_entries` (matching this
project's established additive-migration convention). The cache
repository is extended to actually store and retrieve payloads, keyed
by a checksum of the source text plus provider/stage, and wired into
the translation stage (and its in-stage refinement pass) to skip a
duplicate LLM call when an identical segment has already been
translated/refined by the same provider — satisfying part 04's "avoid
duplicate translations" and part 07's "cache repeated phrases." Cache
entries respect the schema's existing `expires_at` with a sane default
TTL; a cache hit/miss is reported the same way `SpeakerDetectionWorker`
reports its `"fallback"` flag (a `metadata_json` indicator), not a new
ad hoc shape.

**WP-3 (frontend/electron): the real Dashboard page.** Replaces the
placeholder with recent-projects/queue-activity/system-health panels
(per the placeholder's own existing description), consuming WP-1's
`/system/metrics` endpoint via a new IPC data proxy following the
established `backend:get-x` convention. Poll-based refresh, not a push
event — consistent with Phase 19's provider-health precedent (no ADR
has ever committed to a push channel for this class of on-demand
data); a dashboard refresh interval is a simpler, sufficient fit.

---

## Alternatives Considered

* **`pynvml`/`nvidia-ml-py` for VRAM querying** — rejected: `torch` is
  already installed transitively at the exact version this environment
  uses; no new dependency is needed for the same information.
* **Eager per-job provider unload** (call `shutdown()` after every
  single job) — rejected: reintroduces the multi-second-to-tens-of-
  seconds cold-load cost on the very next job of the same kind; an
  idle-timeout preserves warm-model reuse for back-to-back jobs while
  still bounding worst-case simultaneous VRAM residency.
* **A push-based `system.metrics` SSE event** — rejected: no ADR has
  ever committed one for this class of data (mirrors Phase 19's
  provider-health decision); a poll-based dashboard refresh is simpler
  and sufficient for a desktop app's own resource metrics.
* **Exposing the render/GPU resource thresholds via Phase 19's
  settings registry** — deferred: keeps this phase's DB/settings
  surface unchanged; thresholds stay code-level constants for now,
  revisit only if real usage shows the defaults wrong.

---

## Migration

One additive Alembic migration: `cache_entries.payload` (nullable, no
backfill needed — existing rows, if any, simply have no payload yet).
No other schema changes.

---

## Risks

* `torch.cuda.mem_get_info()` reports device-wide free VRAM, not
  KhmerDub-Studio-specific usage — another process on the same GPU
  (e.g. the user's own tools) affects the reading. Accepted: the
  render-slot's existing CPU/RAM/disk check has the identical
  whole-machine-visibility posture already.
  * The idle-unload window is a single global constant this phase, not
  per-category — a worse fit for a category with very different usage
  cadences (e.g. TTS synthesized once near the end of a job vs.
  translation used mid-pipeline) is a real possibility; revisit with
  per-category windows only if real usage shows the single constant
  wrong.
* Phrase-cache hits change provider-latency metrics (a cached hit is
  near-instant) — WP-1's `/system/metrics` "provider latency" figure
  and WP-2's cache land in the same phase, so this interaction is
  intentional, not a surprise discovered later.

---

## Related Documents

15 Security & Performance / 02 System Architecture / 04 Coding
Standards / 05 Backend Architecture / 10 Queue System

ADR-0008 (the scheduler and resource-manager shape this phase
extends, not replaces)

ADR-0014 (the `cache_entries` payload-column gap this phase resolves)

ADR-0019 (the unguarded `queue_ai_concurrency` exposure this phase
makes safe)

---

# ADR-0021

Title

Testing & Quality Assurance: GitHub Actions CI, Per-Layer Coverage
Enforcement, and Targeted Recovery/Outage Scenario Tests

Date

2026-07-13

Status

Accepted

---

## Context

Phase 21 is the first phase since Phase 6 that adds no new pipeline
stage — the 9-stage pipeline (ADR-0008) has been fully real since
Phase 18 (Export), and Phase 20 closed out performance work. ROADMAP.md
leaves Phase 21's deliverables to be "defined in TASKS.md when the
phase is planned"; a full brainstorming pass (`docs/superpowers/specs/
2026-07-13-phase21-testing-qa-design.md`) did that planning.

IMPLEMENTATION_SPEC.md's pre-insertion "Phase 17 — Testing" entry lists
Unit/Integration/End-to-end/Benchmark tests, DoD "All tests pass." The
engineering handbook's part 14 (Testing Strategy) describes a much
larger aspirational scope: the full testing pyramid, AI validation,
media validation, performance/stress/recovery/security/compatibility
testing, a curated benchmark dataset, CI, and per-layer coverage
targets (Domain 90% / Application 85% / Infrastructure 75% / UI 70%).

Verified directly before scoping, not assumed:

* 581 backend / 977 frontend tests already exist, one phase at a time
  since Phase 6. A full 9-stage pipeline integration test already
  exists (`backend/tests/integration/test_scheduler.py::
  test_full_pipeline_run_persists_every_stage_and_completes`), against
  fakes/doubles.
* **No CI configuration exists anywhere** (`.github/workflows/` is
  empty/absent), despite a `git remote` (`github.com/lymakara-dev/
  khmerdub-studio`) now existing — earlier project notes recording "no
  remote" are stale.
* `pytest-cov` is an installed dev dependency, wired to nothing.
* No frontend E2E tooling exists (Vitest unit tests only).
* `docs/benchmarks/` is an empty scaffolded directory.
* Meaningful recovery/security ground is **already** covered:
  `test_path_validation.py`, `test_retry_policy.py`,
  `test_settings_registry.py`, queue-recovery assertions inside
  `test_scheduler.py`/`test_queue_api.py`. Phase 20's
  `StdlibResourceManager` (`backend/app/application/queue/
  resource_manager.py`) already gates render capacity on real
  `shutil.disk_usage` checks (`check_render_capacity`/`_check_disk`) —
  a low-disk-space scenario test can drive this real mechanism, not
  add new production code for it.

The handbook's full scope is too large for one phase: curated-media
benchmarking with human-graded AI quality scoring is an ongoing
practice, not a one-time deliverable; full frontend E2E automation
(Playwright against the real Electron app) is a standing tooling
investment with real maintenance cost. Both are named explicitly as
deferred below, not silently dropped — confirmed with the user one
scope decision at a time during brainstorming, not decided
unilaterally.

---

## Decision

**Five scope calls**, each confirmed individually before design:

1. **CI: in scope.** Stand up GitHub Actions now that a remote exists,
   mirroring the existing local quality gates exactly.
2. **Frontend E2E: deferred.** The existing full-pipeline backend
   integration test plus the established per-phase-closure CDP
   live-check technique already cover this at reasonable cost.
3. **Coverage: measured AND enforced** as CI-failing gates at the
   handbook's four layer thresholds, not just reported.
4. **Curated benchmark dataset + human-graded AI validation:
   deferred.** Needs real curated media this project doesn't have;
   better suited to its own future initiative or Phase 25's manual QA
   pass.
5. **Stress/recovery/security: targeted scenario tests for named gaps
   only**, not generic volume stress (e.g. "100 queued videos" has no
   real value for a single-user desktop app).

**WP-1 (backend + frontend): CI + coverage enforcement.** A new
`.github/workflows/ci.yml`, triggered on push to `main` and on
`pull_request`, runs two jobs mirroring the existing local quality
gate exactly (same commands, no CI-only divergent recipe): backend
(`uv sync` → `ruff check .` → `mypy` bare-invocation, the canonical
`backend.app`-only scope → `pytest -q --cov=backend/app --cov-report=
term-missing` → build check) and frontend (`npm ci` → `tsc -b` →
`oxlint` → `npm test` → `npm run build` → `npm run build:electron`).
Coverage.py's `fail_under` is not natively per-directory, so a new
`scripts/check_coverage.py` reads coverage data by module prefix
against `backend/app`'s real layout: `domain/` ≥ 90%, `application/` ≥
85%, and `infrastructure/` + `providers/` + `workers/` + `api/` +
`config/` (folded together — the handbook names exactly four layers,
and everything outside domain/application/UI is an adapter or entry
point) ≥ 75%. Frontend UI ≥ 70% uses Vitest's own built-in
`coverage.thresholds` (new `@vitest/coverage-v8` dependency), no
separate script needed.

**WP-2 (backend only): targeted scenario tests.** Three new
integration test modules, each against real scheduler/worker code with
fakes only at the provider/filesystem boundary (this project's
established testing style, not a new one): `test_process_restart_
recovery.py` (a fresh scheduler instance against the same DB after a
simulated process restart — real recovery-across-restart behavior,
distinct from the existing in-process retry-policy unit tests);
`test_low_disk_space.py` (drives `StdlibResourceManager.
check_render_capacity`/`_check_disk` end-to-end through the real
scheduler with a low-threshold resource manager); `test_provider_
outage_recovery.py` (a fake provider failing N times then recovering,
or failing permanently, asserting the existing retry policy and
per-segment graceful-degrade postures from Phases 12/13/15 actually
engage end-to-end through the scheduler).

**WP-3 (docs + closure): coverage remediation, manual QA doc,
closure.** Any layer missing its WP-1 threshold after WP-2 lands gets
targeted backfill tests, capped: a miss that isn't cheaply fixable
becomes a Low Priority TASKS.md follow-up rather than blocking
closure — an untuned target must not hold the phase hostage. A new
`docs/engineering/testing/manual-qa-checklist.md` converts handbook
part 14's "Manual Testing"/"Release Checklist" prose into an actual
reusable checklist. Standard closure: ROADMAP.md milestone flip,
TASKS.md rewritten for Phase 22.

---

## Alternatives Considered

* **Scenarios-first, CI-last WP ordering** — rejected: CI would be
  configured only once against a stable final test count, but there
  would be zero regression protection during the exact window new
  scenario-test-writing mistakes are most likely (WP-2).
* **One combined WP** for CI + coverage + scenario tests — rejected:
  a much larger single diff to review, higher risk of an implementer
  conflating unrelated concerns (CI/build config vs. new test logic).
* **Full frontend E2E now** (Playwright driving the real Electron app)
  — deferred, not rejected outright: real ongoing maintenance cost
  (fixture videos, CI wiring, flakiness triage) the existing backend
  integration test + CDP live-check technique don't have. Revisit if
  a UI regression actually slips through that only E2E would catch.
* **Curated benchmark dataset now** — deferred: open-ended, ongoing
  practice requiring real curated media (short/long/noisy/multi-
  speaker/invalid videos) this project doesn't have; forcing it into
  one phase's checklist would produce a token gesture, not a real
  benchmark process.
* **Generic volume/load stress tests** (e.g. "100 queued videos") —
  rejected: low value for a single-user desktop app; the targeted
  scenario tests (WP-2) address the handbook gaps that actually matter
  here.

---

## Migration

None. No schema changes.

---

## Risks

* Coverage thresholds are enforced from a first real measurement, not
  a value tuned against this codebase's actual shape — WP-3's capped
  remediation (Low Priority follow-up, not a closure blocker) is the
  deliberate mitigation for a threshold that turns out miscalibrated.
* Folding `providers/`/`workers/`/`api/`/`config/` into one
  "infrastructure" coverage bucket means a well-covered subdirectory
  can mask a poorly-covered one within the same bucket — accepted as
  the simplest mapping onto the handbook's four named layers; revisit
  with finer-grained buckets only if this masking actually hides a
  real gap.
* GitHub Actions minutes/secrets management is new operational surface
  for a previously CI-less, solo, direct-to-main project — no secrets
  are required for this phase's jobs (lint/test/build only, no deploy/
  publish step), which keeps the new surface minimal.

---

## Related Documents

14 Testing Strategy / 02 System Architecture / 04 Coding Standards

ADR-0008 (the scheduler `test_full_pipeline_run_persists_every_stage_
and_completes` integration test already exercises, and WP-2's scenario
tests extend)

ADR-0020 (the `StdlibResourceManager` disk-space gating WP-2's
low-disk-space test drives end-to-end)

`docs/superpowers/specs/2026-07-13-phase21-testing-qa-design.md` (the
brainstorming spec this ADR formalizes)

---

# ADR-0022

Title

Plugin System: Filesystem-Discovered Speech/Translation/TTS Provider
Plugins with Explicit Opt-In

Date

2026-07-14

Status

Accepted

---

## Context

`backend/app/providers/registry.py`'s module docstring has cited "ADR-
0011: no manifests, no plugin discovery, no hot-swap — Phases 18/21"
since Phase 8; neither of those phases delivered it, and ROADMAP.md's
Phase 22 milestone ("Plugin System") is the next unplanned phase, so it
lands here. The engineering handbook already sketches a target shape
that this ADR formalizes rather than invents: a plugin manifest with
five fields (`name`/`version`/`provider_type`/`entry_point`/
`minimum_sdk_version`, `docs/engineering/08-provider-system.md:264-
272`), a "Plugin SDK Roadmap" scoping Version 1 to Speech/Translation/
TTS providers only (`docs/engineering/16-deployment-roadmap.md:208-
227`), and a "Plugin Security" section requiring plugins to "declare
permissions, use approved interfaces, run within defined boundaries,
be version compatible" while deferring signing to "future versions"
(`docs/engineering/15-security-performance.md:98-107`).

Verified directly before scoping, not assumed: zero plugin/manifest/
entry_point/dynamic-import code exists anywhere in `backend/` (grep
confirmed); the only matches are the docstring negations above.
`ProviderRegistry` (`registry.py`) is a plain `dict[ProviderCategory,
BaseProvider]` — exactly one provider per category, `register()`
already documented as "register (or replace)". `default_provider_
registry()` hardcodes four provider instances read from `Settings`.
Phase 19's whitelisted-settings pattern (`settings_registry.py`,
`RegisteredSetting(key=..., requires_restart=True)`) already exists
and is the natural home for a plugin-enablement setting.

A full brainstorming pass (`docs/superpowers/specs/2026-07-14-
phase22-plugin-system-design.md`) resolved six scope calls with the
user via `AskUserQuestion`, one at a time, before this ADR was written.

---

## Decision

**Six scope calls**, each confirmed individually before design:

1. **Discovery: filesystem plugin directory.** A designated
   `<data_directory>/plugins/` folder, each subdirectory one plugin
   (`manifest.toml` + a local Python module) — not pip-installed
   `entry_points` packages (heavier friction for a packaged Electron
   desktop app whose runtime-installability story isn't settled until
   Phase 23) and not bare config-declared module paths (no structured
   per-plugin manifest).
2. **Security: declare + validate manifest only.** Manifest shape
   validation and a `minimum_sdk_version` compatibility gate; no
   runtime permission enforcement or sandboxing. A loaded plugin is
   trusted, in-process Python at the same trust level as any other
   dependency already in the venv — appropriate for a local desktop
   app where the user chose to drop the plugin in themselves. Signing
   remains explicitly deferred per the handbook's own "future
   versions" language.
3. **Provider scope: Speech/Translation/TTS only.** Matches the
   handbook's documented Version 1 list exactly; Diarization (added
   Phase 10, not named in that list) is not made plugin-loadable this
   phase.
4. **UI: backend-only.** No new Settings tab. A single read-only
   `GET /api/v1/plugins` endpoint gives visibility; enabling a plugin
   is a `Settings` value change via the existing Phase 19 settings
   API, not a new mutation endpoint or UI control.
5. **Activation: explicit opt-in via `Settings.enabled_plugins`.** A
   discovered, validated plugin does not automatically replace a
   built-in provider — only plugins named in the new whitelisted
   `enabled_plugins` setting (`requires_restart=True`) actually get
   registered. The field is `str = ""` (comma-separated plugin names),
   not `tuple[str, ...]`: `settings_registry.py`'s
   `validate_value`/`serialize_value`/`registered_type_name` (Phase
   19) only support `bool | int | str` fields, and widening that
   whitelist mechanism to a fourth type is out of this phase's scope —
   caught during plan-writing, not assumed. A `parse_enabled_plugins()`
   helper splits/strips/dedupes-empty at every consumption site. Zero
   plugins present or enabled leaves today's behavior byte-for-byte
   unchanged. Two enabled plugins targeting the same category is a
   hard startup configuration error, not a silent
   pick.
6. **Manifest format: TOML, `"module:ClassName"` entry_point.**
   Matches this repo's existing Python-ecosystem convention
   (`pyproject.toml`) and is more forgiving to hand-author than JSON.
   `entry_point` resolves via `importlib.util.spec_from_file_location`
   relative to the plugin's own folder — no `sys.path` mutation, no
   pip install.

**Failure handling: skip-and-continue**, the seventh call, confirmed
alongside the others: a plugin that fails manifest validation, version
compatibility, import, or ABC compliance is recorded as
`status="failed"` with a human-readable reason and excluded from
consideration — the app boots normally on built-in providers only.
The sole exception is the ambiguous-category conflict above, which
fails startup outright because it is a user-fixable configuration
contradiction, not a flaky third-party plugin.

**Components** (single WP — see implementation plan for task
breakdown): `plugin_manifest.py` (manifest parsing, `PLUGIN_SDK_
VERSION`, compatibility check) and `plugin_loader.py`
(`discover_plugins()`, `@lru_cache`-wrapped `default_discover_
plugins()`) both new under `backend/app/providers/`; `registry.py`
gains the enabled-plugin resolution step and `PluginConfigurationError`;
`settings.py`/`settings_registry.py` gain `enabled_plugins`; a new
`backend/app/api/v1/plugins.py` router exposes `GET /api/v1/plugins`;
`main.py`'s lifespan gains a boot-time conflict check alongside the
existing `run_startup_recovery()` call.

---

## Alternatives Considered

* **Auto-activate on discovery** (any valid plugin found immediately
  replaces its category's built-in provider) — rejected: means
  dropping a folder into `plugins/` silently changes which engine
  transcribes/translates/synthesizes on next launch, too large a trust
  jump for unsandboxed in-process code; explicit opt-in costs one
  extra setting and removes the surprise.
* **Python package `entry_points`** (pip-installed plugin packages,
  discovered via `importlib.metadata.entry_points()`) — deferred, not
  rejected outright: the standard extensible-Python-app pattern, but
  requires installing into the app's bundled runtime, whose packaging
  story (Phase 23) doesn't exist yet. Revisit once packaging is real.
* **Hard failure on any invalid plugin** — rejected: a stray or
  half-installed plugin folder would brick the whole app on next
  launch; too large a blast radius for something optional.
* **JSON manifest** — rejected: no existing precedent for hand-
  authored JSON config in this repo (existing JSON is all API
  payloads/generated data); TOML matches `pyproject.toml` and supports
  comments.
* **Including Diarization in v1 scope** — rejected: the handbook's own
  Version 1 list doesn't name it; adding it unilaterally would expand
  scope beyond what's already documented and decided.

---

## Migration

None. No schema changes. `Settings.enabled_plugins` defaults to `""`,
so existing deployments/tests see no behavior change until a plugin is
both dropped in and explicitly enabled.

---

## Risks

* A loaded plugin is unsandboxed in-process Python — equivalent to
  installing an arbitrary dependency, not a real security boundary.
  Accepted per scope call 2; revisit if this project's trust model
  changes (e.g. a future marketplace/remote-plugin version, already
  named as out of scope here).
* `entry_point` resolution imports every *discovered* plugin's module
  (not just enabled ones) in order to ABC-check it, so a plugin with
  expensive or side-effecting top-level module code pays that cost at
  every process start regardless of whether it's enabled. Accepted as
  the simplest design; revisit only if a real plugin's import cost
  becomes a measured problem.
* `PLUGIN_SDK_VERSION` starts at a value this phase invents (`1.0.0`)
  with no prior plugins to validate compatibility semantics against —
  the tuple-comparison check is intentionally simple and will need
  real-world plugin authoring experience to prove out.

---

## Related Documents

08 Provider System / 15 Security & Performance / 16 Deployment
Roadmap / 02 System Architecture (Plugin Architecture section)

ADR-0011 (the original "no manifests, no plugin discovery" deferral
this ADR resolves)

ADR-0019 (the whitelisted settings registry `enabled_plugins` extends)

`docs/superpowers/specs/2026-07-14-phase22-plugin-system-design.md`
(the brainstorming spec this ADR formalizes)

---

# ADR-0023

Title

Packaging: Linux AppImage with a Bundled CUDA Python Runtime,
Auto-Update Deferred

Date

2026-07-14

Status

Accepted

---

## Context

The backend is spawned via `uv run --extra dev python -m uvicorn
backend.app.main:app ...` (`frontend/electron/config.ts`,
`createShellConfig`) — a pure development mechanism requiring `uv`,
Python 3.13, and this repository's full source checkout (`cwd:
repoRoot`) on the machine. No mechanism exists for running the backend
without them, and the AI dependency stack is heavy (torch+CUDA,
faster-whisper, pyannote's dependency tree, transformers/MMS-TTS) — a
packaging risk flagged as early as the Phase 10 sprint notes. The
engineering handbook's Deployment & Roadmap part
(`docs/engineering/16-deployment-roadmap.md`) describes a far larger
aspirational scope for this milestone: multi-platform installers
(AppImage/deb/rpm/Windows installer+zip, macOS DMG), code signing, a
full auto-update system (signed metadata, rollback, delta updates,
user consent), and project-file schema migration — matching this
project's established pattern, the phase scopes down from that text
via explicit choices with the user, not silently.

Verified directly before scoping, not assumed: no `electron-builder`
or `electron-updater` dependency exists anywhere (`frontend/
package.json` grep); no packaging config of any kind exists; `npm run
build`/`build:electron` only compile TypeScript/bundle the renderer —
neither produces a distributable package. ADR-0007 already made this
app database-authoritative with no on-disk project file, so the
handbook's "Project File Compatibility" section does not apply as
literally written. `main.ts` already resolves `app.getPath("userData")`
for logs — an existing, reusable precedent for where packaged-mode
per-user data belongs. The handbook's "Backup Strategy" section, by
contrast, is already fully implemented: `create_pre_migration_backup()`
(`backend/app/infrastructure/database/backup.py`, part 19) already
runs unconditionally before every Alembic migration attempt, tested in
`backend/tests/integration/test_backup.py` — caught by grepping for
existing backup infrastructure during plan-writing, after an earlier
draft of this ADR incorrectly scoped it as new work.

A full brainstorming pass (`docs/superpowers/specs/2026-07-14-
phase23-packaging-design.md`) resolved seven scope calls with the
user via `AskUserQuestion`, one at a time, before this ADR was
written.

---

## Decision

**Seven scope calls**, each confirmed individually before design:

1. **Python bundling: a portable Python + venv as an Electron
   `extraResource`.** Not PyInstaller/Nuitka freezing (real,
   undocumented friction with PyTorch/CUDA's dynamic loading — would
   need its own spike to de-risk) and not "require a system Python"
   (doesn't fulfill the handbook's actual self-containment goal).
   Stays close to how the app already runs in dev — same `uvicorn`
   entry point, same code — only the interpreter/package source
   changes.
2. **Platform: Linux only this phase.** The only platform with a real
   machine to both build AND verify on, including the GPU-dependent
   bundled CUDA/torch stack. Windows/macOS deferred rather than
   cross-compiled blind.
3. **Format: AppImage only.** electron-builder's simplest Linux
   target; deb/rpm's maintainer-script/dependency-metadata work
   deferred.
4. **Auto-update: deferred entirely.** No update-feed hosting or
   code-signing infrastructure exists yet, and deciding them under
   this phase would be premature — revisit once there's an actual
   release to auto-update *to*. The ROADMAP milestone keeps its
   existing name ("Packaging & Auto Update") per this project's
   standing rule against renaming a phase's milestone even when
   delivered scope is narrower (precedent: Phase 14 "Timeline
   Editor").
5. **DB migration safety: already solved, verified not assumed —
   nothing new needed.** `create_pre_migration_backup()` already runs
   unconditionally before every Alembic migration attempt and already
   has test coverage (`test_backup.py`). ADR-0007's no-project-file
   design means the handbook's "Project File Compatibility" section
   doesn't apply literally, but "Backup Strategy" was, in fact,
   already built in an earlier phase — packaging introduces no new
   risk beyond what this mechanism already protects against.
6. **CI: a new packaging job, artifact only, no release publish.**
   Extends the Phase 21 CI workflow to build the AppImage and upload
   it as a build artifact on a Linux runner — proves reproducibility
   outside the one dev machine without yet deciding distribution.
7. **Bundled torch: CUDA-enabled, matching dev.** The packaged
   AppImage behaves identically to dev on this machine — real
   GPU-accelerated inference, consistent with Phase 20's GPU-aware
   scheduling work. Installer size will be several GB, an accepted
   tradeoff. CPU-only was rejected as a real, severe performance
   regression versus that work. A CUDA-enabled wheel does not require
   a GPU to be present to import/run — `torch.cuda.is_available()`
   returns `False` and providers already fall back to CPU, unrelated
   to packaging.

**Architecture.** A build-time step (`scripts/build_python_runtime.sh`)
uses `uv` to produce a relocatable, production-only Python 3.13 +
dependency set (`--extra dev` excluded, CUDA torch included) into
`dist/python-runtime/`; `electron-builder` bundles it as an
`extraResource`, producing a Linux AppImage. `createShellConfig
(isPackaged)` — already threading `isPackaged` through, unused for
this purpose today — branches: dev keeps the existing `uv run` spawn;
packaged mode spawns the bundled interpreter
(`<resourcesPath>/python-runtime/bin/python -m uvicorn ...`) with a
new `KHMERDUB_DATA_DIR` env var (sourced from `app.getPath
("userData")`, mirroring the existing logs precedent) replacing the
relative dev-tree `data_directory` default, since an AppImage mount is
read-only.

---

## Alternatives Considered

* **PyInstaller/Nuitka freezing into a standalone executable** —
  deferred, not rejected outright: smaller attack surface and
  arguably cleaner, but freezing tools have real, documented friction
  with PyTorch/CUDA's dynamic loading and native extensions. Revisit
  as its own spike if the bundled-venv approach proves genuinely
  inadequate (e.g. size becomes a hard blocker).
* **Require a system Python** — rejected: ships the Electron shell
  only, still expects `uv`/Python present separately, which doesn't
  fulfill "reliable desktop releases" for a non-technical end user.
* **Windows/macOS this phase** — deferred: neither has a real test
  machine, so packages for them would never have actually been
  launched before shipping — an unacceptable risk for a
  bundled-Python app where native dependency issues are exactly the
  kind of thing that only surfaces by running it.
* **deb/rpm this phase** — deferred: real packaging-metadata work
  (maintainer scripts, dependency declarations) for marginal benefit
  before there is even a first real release.
* **Wire electron-updater against GitHub Releases, unsigned** —
  rejected: gets update plumbing in place early at the cost of
  shipping an update path that isn't yet trustworthy enough for a
  real public release, and Windows/macOS (where unsigned updates are
  actively refused/scare-warned) are moot since both are deferred
  anyway.
* **CPU-only bundled torch** — rejected: real, severe performance
  regression versus multiple phases' GPU optimization work; would also
  need its own settings/detection story for GPU-equipped users.
* **A full project-file/schema-migration framework** — superseded by
  ADR-0007's no-project-file, database-authoritative design; the
  already-existing `create_pre_migration_backup()` mechanism is this
  project's right-sized answer to the real risk that decision leaves,
  and needed no new work this phase.

---

## Migration

None. No schema changes. Packaged-mode behavior is entirely new code
paths (`isPackaged` branches); dev-mode behavior is unchanged.

---

## Risks

* Installer size will be multi-gigabyte (CUDA torch + the full AI
  dependency stack) — accepted per scope call 7 as the cost of a
  genuinely GPU-capable local-AI desktop app; revisit only if this
  becomes a measured, real adoption blocker.
* This phase's packaging has been built and verified on exactly one
  machine (this dev machine's specific Linux distribution, kernel, and
  GPU/driver combination) — real portability across other Linux
  distributions/driver versions is unproven. Accepted as the necessary
  first step; the CI packaging job (scope call 6) at least proves the
  build itself is reproducible outside this one machine, though it
  does not prove runtime portability across distributions.
* No code signing: an unsigned AppImage may trigger OS-level warnings
  on some distributions/security postures. Accepted as low-stakes for
  a pre-1.0, non-public-release-yet project; revisit alongside
  auto-update and any public distribution decision.
* `create_pre_migration_backup()` (pre-existing, not new this phase)
  backs up on *every* app launch that finds an existing, schema-having
  SQLite file — not gated on whether a migration is actually pending —
  with no automatic cleanup of old backups. A developer's occasional
  dev-server restarts never made this consequential; a packaged app a
  real user launches daily will accumulate backup files indefinitely.
  Not a regression this phase introduces, but newly relevant once real
  end users exist — recorded as a Low Priority follow-up (a retention/
  cleanup policy), not a blocker, since disk cost per backup is small
  (SQLite files are small in this project) and correctness ships
  either way.
  accepted as a Low Priority follow-up, not a blocker, since SQLite
  files in this project are small and migrations are infrequent.

---

## Related Documents

16 Deployment & Roadmap / 02 System Architecture / 12 Electron IPC
(backend process lifecycle)

ADR-0007 (the no-project-file, database-authoritative design this
ADR's migration-safety scope call is sized against)

ADR-0020 (the GPU-aware scheduling work scope call 7's CUDA-torch
decision stays consistent with)

`docs/superpowers/specs/2026-07-14-phase23-packaging-design.md` (the
brainstorming spec this ADR formalizes)

---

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

---

## Migration

None. No code changes, no schema changes. Adds `LICENSE` at the repo
root and a License section to `README.md`; does not alter any existing
file's license status retroactively (this ADR documents the project's
first stated license, not a change from a prior one).

---

## Risks

* PolyForm Noncommercial 1.0.0 is a less widely recognized license than
  MIT/Apache-2.0/GPL — some contributors or downstream users may need
  to read the actual terms rather than recognize the name instantly.
  Accepted: `README.md` links directly to the license text and states
  the constraint in plain language alongside the license name.
* This ADR does not resolve the MMS-TTS commercial-license question —
  it only gives the project's own code a license consistent with
  today's reality. The actual "can this ship commercially" decision
  remains open and must be revisited explicitly (tracked since
  ADR-0015, reaffirmed here) before any commercial release.

---

## Related Documents

ADR-0015 (the MMS-TTS CC-BY-NC-4.0 constraint this decision responds
to)

`docs/superpowers/specs/2026-07-14-phase24-documentation-finalization-design.md`
(the brainstorming spec this ADR formalizes)

`README.md` (surfaces this license and the MMS-TTS constraint to any
reader of the repository)

---

# Future ADR Numbers

Reserve numbers sequentially.

ADR-0025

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
