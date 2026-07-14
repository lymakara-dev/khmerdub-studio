# ROADMAP.md

# KhmerDub Studio Roadmap

Version: 2.0

Status: Active Development

---

# Purpose

This roadmap tracks the long-term implementation progress of KhmerDub Studio.

It records milestone completion only.

Implementation details, architecture, coding standards, and specifications are maintained separately.

Progress is updated only after a phase is fully completed and reviewed.

---

# Project Progress

| Phase | Milestone                      | Status        |
| ----- | ------------------------------ | ------------- |
| 0     | Documentation & Planning       | ✅ Complete    |
| 1     | Backend Foundation             | ✅ Complete    |
| 2     | Frontend Foundation            | ✅ Complete    |
| 3     | Electron Foundation            | ✅ Complete    |
| 4     | Database & Persistence         | ✅ Complete    |
| 5     | Project Management             | ✅ Complete    |
| 6     | Queue Engine                   | ✅ Complete    |
| 7     | Video Import                   | ✅ Complete    |
| 8     | FFmpeg Core Pipeline           | ✅ Complete    |
| 9     | Speech Recognition             | ✅ Complete    |
| 10    | Speaker Analysis               | ✅ Complete    |
| 11    | Translation Engine             | ✅ Complete    |
| 12    | Khmer Refinement               | ✅ Complete    |
| 13    | Text-to-Speech                 | ✅ Complete    |
| 14    | Timeline Editor                | ✅ Complete    |
| 15    | Audio Synchronization          | ✅ Complete    |
| 16    | Rendering Pipeline             | ✅ Complete    |
| 17    | Asset Management               | ✅ Complete    |
| 18    | Export                         | ✅ Complete    |
| 19    | Settings & Provider Management | ✅ Complete    |
| 20    | Performance Optimization       | ✅ Complete    |
| 21    | Testing & Quality Assurance    | ✅ Complete    |
| 22    | Plugin System                  | ✅ Complete    |
| 23    | Packaging & Auto Update        | ✅ Complete    |
| 24    | Documentation Finalization     | ✅ Complete    |
| 25    | Release Candidate              | ✅ Complete    |

---

# Current Sprint

Current Phase

**None — the roadmap is complete.**

Status

✅ All 26 phases (0–25) complete

Phase 25 (Release Candidate) is complete and was the roadmap's final
phase. This is a final QA + polish milestone, not a public release —
no git tag or public artifact publish has happened. See the Final
Release Goal section below and `TASKS.md`'s Phase 25 sprint notes for
what was verified.

(Phase 18 — Export was inserted on 2026-07-10 by user decision, resolving
the gap ADR-0016 surfaced: the original v2.0 table had no Export phase.
Phases after 17 shifted down by one — references to "Phase 18 Settings",
"Phase 19 Performance Optimization", or "Phase 22 Packaging" in notes
written before this date use the pre-insertion numbering.)

---

# Completed Milestones

## Phase 0 — Documentation & Planning

Status

✅ Complete

Deliverables

* Repository structure
* Engineering Handbook
* Implementation Specification
* Architecture Decision Records
* AI Agent Guide
* Roadmap
* Active Task Tracker
* Technical Specifications
* Development standards

## Phase 1 — Backend Foundation

Status

✅ Complete

Deliverables

* FastAPI application with lifecycle management
* Configuration system (environment variables, `KHMERDUB_` prefix)
* Structured JSON logging with request ID correlation
* SQLAlchemy + Alembic + SQLite with foreign key enforcement
* Versioned API (`/api/v1`) with `/health` and `/system` endpoints
* OpenAPI / Swagger UI
* Request context middleware and structured error envelopes
* Test suite (pytest), `ruff` and `mypy --strict` clean

## Phase 2 — Frontend Foundation

Status

✅ Complete

Deliverables

* Vite + React + TypeScript application (strict mode), folder structure per handbook part 03
* Tailwind CSS and shadcn/ui operational; base application layout per handbook part 06
* React Router with lazy-loaded pages
* Electron shell: main process, sandboxed preload (context isolation on), window management
* Backend process management (spawn, health check, graceful shutdown)
* Typed IPC contract per handbook part 12 with sender validation
* Zustand store and TanStack Query client
* Backend API service layer with Zod validation of the part 20 envelope
* IPC data bridge: renderer data requests travel Component → Service → IPC Client → Electron Main → Backend (HTTP fallback only outside Electron)
* Quality gate: `tsc` clean, Vite and Electron builds pass, oxlint clean; live integration check (Electron boot → backend spawn → /system over IPC) passed

## Phase 3 — Electron Foundation

Status

✅ Complete

Deliverables

* Native file dialogs (Open Project, Save Project, Import Videos, Export Folder) over typed, sender-validated IPC; main-process-only dialog invocation with path sanitization per handbook part 12
* Native application menu with keyboard accelerators (parts 13/21)
* Window size/position persisted to `userData` and restored on launch
* Main-process file logging under `userData/logs`, flushed on shutdown
* App identity fixed: `productName: KhmerDub Studio` (stable `userData` path)
* Frontend test stack decided and recorded (ADR-0006: Vitest + React Testing Library); `npm test` runs headlessly
* IPC contract tests for every registered channel; unit tests for renderer clients (both transports), main-process backend client, handler sender validation, and dialog path sanitization — 108 tests
* Quality gate: `npm test` 108/108, `tsc -b` clean, Vite and Electron builds pass, oxlint clean; live check (Electron boot → menu → backend spawn → /system over IPC → dialogs exposed → graceful quit persisting window state and flushing logs) passed

## Phase 4 — Database & Persistence

Status

✅ Complete

Deliverables

* Full application schema per handbook part 19: 15 SQLAlchemy 2.x typed ORM models (projects, videos, jobs, stage checkpoints, transcripts, segments, speakers, translations, voice assignments, TTS outputs, render jobs, assets, settings, cache entries, logs) with UUID primary keys, timestamps, RESTRICT-delete/CASCADE-update foreign keys, spec'd unique constraints, and a justified index set
* Reversible Alembic migration on the Phase 1 baseline; upgrade → downgrade → upgrade integrity test
* Domain layer per part 05: entity dataclasses and 8 aggregate repository interfaces with no FastAPI/SQLAlchemy imports; SQLite implementations with unit-of-work transactions (`session_scope`), ordered subtree deletes, settings/cache upserts, batch inserts, N+1 guard
* Automatic pre-migration backup via the SQLite backup API (failure aborts migration); integrity helpers: foreign-key check, orphan detection, expired-cache cleanup
* Quality gate: `ruff` clean, `mypy --strict` clean (79 files), `pytest` 42 passed

## Phase 5 — Project Management

Status

✅ Complete

Deliverables

* ADR-0007: database-authoritative projects (no project file in v1); recency via a nullable indexed `last_opened_at` (migration `0003`), set only through PATCH's server-side `mark_opened` trigger
* Application layer per part 05 (commands/queries owning the unit of work); `/api/v1/projects` implements the five part 20 endpoints with envelopes, `PROJECT_NOT_FOUND`, and validation; DELETE walks the subtree-delete path with an integrity-verified no-orphans test
* The four part 20 `project:*` IPC commands plus five sender-validated data-proxy channels; main-process active-project store and window-title integration; payload validators mirroring the backend
* Frontend project library per parts 06/13/21: Zod schemas, data service over both transports, shell-command wrappers with browser fallbacks, TanStack Query list + Zustand active id, and the projects page (create with native directory picker, open, rename, delete with confirmation, recent-first list)
* Quality gates: backend `ruff`/`mypy --strict` clean, `pytest` 55 passed; frontend `npm test` 255/255, `tsc -b` clean, builds pass, oxlint clean
* Live check in Electron (CDP-driven): create → open (recency + active) → rename via `project:save` → recent-first list → close → delete → 404 → client-side payload rejection, all over real IPC; native window title code-verified (not observable over CDP on Wayland)

## Phase 6 — Queue Engine

Status

✅ Complete

Deliverables

* ADR-0008: canonical job status/stage string vocabularies, the priority integer encoding (low=0/normal=10/high=20/critical=30), and the single `GET /api/v1/events` SSE endpoint
* Domain state machine enforcing the part 10 job lifecycle; a priority scheduler with per-pipeline concurrency (one AI, one render, the render slot resource-gated) and no busy-waiting; a pluggable stage registry with checkpointing exercised by a test stage (real stages arrive in Phases 7+); a retry policy distinguishing retryable/non-retryable failures; cooperative pause/resume/cancel; startup recovery reconciling interrupted jobs against their checkpoints with a recovery report
* `/api/v1/queue/{start,pause,resume,cancel,retry}` + `/queue/status`, `/api/v1/jobs` (list/get/logs/stages) per part 20, and the ADR-0008 SSE stream fanning out every engine event; `Scheduler.start()/stop()` wired into the FastAPI lifespan
* Electron main process holds the single SSE connection (a reconnecting client tolerant of backend restarts) and fans the eight read-only events out to the renderer; `queue:*` IPC commands and job/queue-status data proxies mirroring the Phase 5 `project:*`/`backend:*` conventions
* Queue page per parts 06/13/21: Zod-validated queue service, an event-subscription hook that invalidates lifecycle-event queries and patches high-frequency progress updates directly (never polls), and the queue page (status filter, occupancy panel, per-job start/pause/resume/cancel/retry)
* Quality gates: backend `ruff`/`mypy --strict` (93 files) clean, `pytest` 132 passed; frontend `npm test` 428/428, `tsc -b` clean, Vite + Electron builds pass, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): navigated to the Queue page, confirmed `window.khmerdub` present, the page rendering real (empty) queue state with all-zero status counts, and `getQueueStatus()`/`listJobRecords()` returning live backend data over real IPC
* Phase 6 ships with no real pipeline stages or importable videos (Video Import is Phase 7); job creation exists for tests/dev only, so the queue is expected to be empty until Phase 7 feeds it

## Phase 7 — Video Import

Status

✅ Complete

Deliverables

* ADR-0009: `POST /videos/import` batch request/response shape (per-path `imported`/`skipped` results, partial success), full-file streamed SHA-256 checksum (not sampled), `DUPLICATE_VIDEO` joining `INVALID_MEDIA` as the phase's error codes, and `GET /videos?project_id=` mirroring Phase 6's `?status=` precedent
* FFprobe wrapper and path/checksum validation (part 09/15/22); `ImportVideo` application command batch-validating, probing, checksumming, and deduplicating against both the project's existing videos and the rest of the batch; list/get/delete queries wired onto the Phase 4 video persistence layer
* `/api/v1/videos` (`import`, list by project, get, delete) per part 20 with `INVALID_MEDIA`/`DUPLICATE_VIDEO`/`PROJECT_NOT_FOUND`/`VIDEO_NOT_FOUND`
* `video:*` IPC commands (import/import-folder/list/get/delete), a part 09 recursive folder-import walk, and drag-and-drop resolving dropped `File` objects to real paths via `webUtils.getPathForFile` with main-process revalidation — all three entry points funnel through one `POST /videos/import` submission path
* Video library UI per parts 06/13/21: native-dialog/folder-import/drag-and-drop triggers, a video list with metadata and a placeholder thumbnail (real thumbnails are Phase 8), per-file import error/duplicate feedback, and delete with confirmation, gated on the renderer's active project id
* Quality gates: backend `ruff`/`mypy --strict` (101 files) clean, `pytest` 172 passed; frontend `npm test` 557/557, `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): a real ffmpeg-generated H.264/AAC video imported end-to-end over live IPC (create project → import → list → delete), and separately through the real UI flow (Projects page Open button → Videos page gating → a real video's probed metadata rendering correctly in the list)
* Phase 7 imports videos and extracts metadata only; it does not wire an imported video to a queue job (no real pipeline stages exist until Phase 8+) and does not generate thumbnails/waveforms (deferred to Phase 8, FFmpeg Core Pipeline)

## Phase 8 — FFmpeg Core Pipeline

Status

✅ Complete

Deliverables

* ADR-0010: waveform generation runs inside the existing `extract_audio` stage rather than a new `STAGE_ORDER` entry; thumbnail generation runs synchronously at import time, not as a queue stage; video import automatically creates a job (finally wiring an imported video to a job, the gap Phase 7 deferred) but does not auto-start it — the user starts it from the Queue page; JSON-peaks waveform format computed via stdlib (no new dependency); generated assets stored under `Settings.data_directory/media/<video_id>/`; assets delivered to the renderer via a uniform base64 `GET /videos/{id}/assets` endpoint
* Real `ValidateWorker`/`ExtractAudioWorker` replace the Phase 6 `NoOpStageWorker` placeholders for `Stage.VALIDATE`/`Stage.EXTRACT_AUDIO` only (the other seven stages remain no-ops until Phases 9+); real FFmpeg audio extraction, waveform peak computation, and thumbnail extraction under `infrastructure/ffmpeg/`; a silent video (no audio track) skips extraction/waveform without failing; `ImportVideo` generates a real thumbnail per imported video and creates its linked job; `delete_video` cleans up generated asset files
* `GET /videos/{id}/assets` and a nullable `VideoData.job_id` per part 20/ADR-0010
* `video:get-assets` IPC proxy following the established data-proxy convention
* Video library UI: real per-video thumbnails replace the Phase 7 placeholder, plus a job-status badge and a link to the Queue page to start processing
* Quality gates: backend `ruff`/`mypy` (canonical scope, 106 files) clean, `pytest` 207 passed; frontend `npm test` 581/581, `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): a real ffmpeg-generated video imported end-to-end over live IPC — job created (not auto-started), started via the same call the Queue page's Start button makes, polled to a `completed` terminal status, and all three asset types (`thumbnail`/`audio`/`waveform`) confirmed present with substantial real content; separately confirmed through the real UI (Projects page Open button → Videos page → a real JPEG thumbnail `<img>`, "Completed" status badge, and a working "View in Queue" link)
* A job created this phase only runs two real stages (`validate`/`extract_audio`); every stage after that is still the Phase 6 no-op placeholder until Phases 9+ replace them one at a time — "completed" this phase means "audio extracted," not "fully processed"

## Phase 9 — Speech Recognition

Status

✅ Complete

Deliverables

* ADR-0011: a minimal provider layer (`backend/app/providers/`, part 08's `SpeechProvider` contract + a plain in-code registry) rather than the full part 18 SDK (manifests/discovery/hot-swap deferred to Phases 18/21); Faster-Whisper shipped as the only provider this phase (cloud providers need Phase 18's secure key storage); VAD and language detection folded into the `speech_recognition` stage rather than reopening ADR-0008's stage vocabulary; a re-run deletes prior transcripts before persisting the new one; the transcript read API (`GET /transcripts?video_id=`, `/{id}`, `/{id}/segments`; new `TRANSCRIPT_NOT_FOUND`); tests never load a real model (injectable model factory)
* `backend/app/providers/`: `BaseProvider`/`SpeechProvider` ABCs, typed transcription results shaped for the Phase 4 transcript entities, provider exceptions, and `FasterWhisperProvider` with lazy lock-guarded model load, built-in VAD, native language detection, CUDA→CPU fallback, and `exp(avg_logprob)` confidence mapping; `faster-whisper` pinned as the project's first AI dependency; `whisper_model`/`whisper_device`/`whisper_compute_type` Settings (default `large-v3`/`auto`/`auto`, part 23)
* Real `SpeechRecognitionWorker` replaces the Phase 6 `NoOpStageWorker` for `Stage.SPEECH_RECOGNITION` only (the remaining six stages stay no-op): transcribes the Phase 8 `audio` asset, persists the first `Transcript`/`TranscriptSegment` rows, silent-video skip, coarse checkpoint progress (no streaming seam in the provider interface yet), `PROVIDER_UNAVAILABLE`/`INVALID_MEDIA` error mapping (both already-classified codes — no new ones)
* `GET /transcripts?video_id=`, `/{id}`, `/{id}/segments` per part 20/ADR-0011 — `raw_json` never exposed, read-only (no write endpoints; the pipeline is the only writer)
* `transcript:*` IPC data proxies and a minimal read-only transcript view on the video row (a "Transcript (language)" disclosure, shown only when a transcript exists, expanding to segment timestamps/text/confidence)
* Quality gates: backend `ruff`/`mypy` (canonical scope, 115 files) clean, `pytest` 240 passed; frontend `npm test` 630/630, `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven, first phase to exercise a **real** AI model rather than a fake): with `whisper_model=tiny`/`cpu` (env override, avoiding `large-v3`'s multi-GB download), a real ffmpeg-generated video imported, its auto-created job started via the same call the Queue page's Start button uses, and progressed through real `validate`→`extract_audio`→`speech_recognition` stages to `completed` in under 10 seconds on CPU — real inference correctly determined the synthetic test video had no speech content, persisting a `Transcript` (`language="en"`, `confidence=null`, zero segments — ADR-0011: a valid result, not an error), confirmed both over raw IPC and in the actual rendered UI (a real "Transcript (en)" disclosure expanding to "This transcript has no segments.")
* A job completed this phase runs three real stages (`validate`/`extract_audio`/`speech_recognition`); the remaining six are still Phase 6 no-op placeholders until Phases 10+ replace them one at a time — "completed" means "transcribed," not "fully processed"

## Phase 10 — Speaker Analysis

Status

✅ Complete

Deliverables

* ADR-0012: a diarization-approach tradeoff (Pyannote's gated Hugging Face model access vs. a much heavier dependency tree than Phase 9's) surfaced to and decided by the user — ship Pyannote per part 23's recommendation, with a graceful single-speaker fallback whenever no token/model access is available, so the pipeline never blocks on that precondition and real diarization becomes a config-only upgrade later; `Settings.huggingface_token` kept categorically distinct from Phase 18's deferred cloud-credential storage (a one-time local model gate, not a recurring billed call); a pitch/F0 gender-estimation heuristic; a new `TranscriptRepository.assign_speakers`/`delete_speakers_for_transcript` write path (RESTRICT-safe ordering: null segment FKs before deleting stale speakers)
* `backend/app/providers/diarization.py`: `DiarizationProvider` ABC (`detect_speakers`/`estimate_gender`; `estimate_language` deliberately omitted — Whisper already covers it) and `PyannoteDiarizationProvider` with the same lazy lock-guarded load, injectable-factory testability, and credential-safe logging established in Phase 9; `pyannote.audio`/`numpy` pinned dependencies
* Real `SpeakerDetectionWorker` replaces the Phase 6 `NoOpStageWorker` for `Stage.SPEAKER_DETECTION` only (five stages remain no-op): diarizes the Phase 8 `audio` asset (or falls back to one `SPEAKER_00` speaker on `DiarizationUnavailableError`), assigns segments to speakers by midpoint overlap, estimates gender per speaker (a per-speaker failure degrades to unestimated, never fails the stage), re-run replaces prior speakers atomically
* `GET /transcripts/{id}/speakers` per ADR-0012; `TranscriptSegmentData.speaker_id` (present since Phase 9, always null before now) starts being populated
* `transcript:get-speakers` IPC proxy; the read-only transcript viewer shows each segment's speaker label and estimated gender (still no correction UI)
* Quality gates: backend `ruff`/`mypy` (canonical scope, 118 files) clean, `pytest` 268 passed; frontend `npm test` 650/650, `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): a real ffmpeg-generated video progressed through real `validate`→`extract_audio`→`speech_recognition`→`speaker_detection`→...→`export` stages to `completed`; because the test video's audio has no real speech, `speech_recognition` found zero segments and `speaker_detection` correctly took its zero-segments skip path (not the fallback). The graceful-fallback path was verified separately and directly: the actual production `SpeakerDetectionWorker`, registry-resolved real `PyannoteDiarizationProvider`, and `SqliteTranscriptRepository` were run against a freshly-seeded real database with real segments, confirming the documented `DiarizationUnavailableError` → single `SPEAKER_00` speaker → correct segment assignment chain — but this check used a database disconnected from the live app's own, so it was not driven through the running UI in the same session (no real-speech test audio fixture exists in this environment to trigger the fallback through a live import)
* Real diarization remains unverified end-to-end in any environment on this team as of phase close: no Hugging Face token is configured, and `pyannote.audio==3.3.2` was independently confirmed to fail importing against every currently-resolvable `torchaudio` release (an unrelated, real upstream API removal) — both are absorbed safely by the fallback, but real diarization needs both fixed to ever run
* A job completed this phase runs four real stages (`validate`/`extract_audio`/`speech_recognition`/`speaker_detection`); the remaining five are still Phase 6 no-op placeholders until Phases 11+ replace them one at a time — "completed" means "transcribed and speaker-tagged," not "fully processed"

## Phase 11 — Translation Engine

Status

✅ Complete

Deliverables

* ADR-0013: `translations.segment_id` (`NOT NULL`, unique) added via a new migration, resolving a real Phase 4 schema gap — nothing previously recorded which segment a translation belongs to, blocking any later phase needing to place dubbed content at its original timing; Ollama (genuinely running in this dev environment, no gated model or token unlike Phase 10's Pyannote) shipped as the sole `TranslationProvider`; batch translation with an automatic per-segment fallback inside the provider on a malformed/size-mismatched response; a deliberate divergence from ADR-0012 — no graceful fallback, since part 07 treats translation as the pipeline's core purpose rather than an optional refinement, so a provider failure is a real retryable `PROVIDER_UNAVAILABLE` stage failure with nothing persisted; no auto-pull for a missing Ollama model (a multi-gigabyte download stays an explicit user action)
* `backend/app/providers/translation.py`: `TranslationProvider` ABC (`translate`/`translate_batch`/`supported_languages`) and `OllamaTranslationProvider` calling Ollama's local `/api/generate` directly via `httpx.AsyncClient` (promoted to a main dependency, ships `py.typed`), embedding part 07's Stage 10 translation prompt guidelines; `Settings.ollama_host`/`ollama_translation_model` (defaults `http://localhost:11434`/`qwen3:14b`, part 23)
* Real `TranslationWorker` replaces the Phase 6 `NoOpStageWorker` for `Stage.TRANSLATION` only (four stages remain no-op): batch-translates the canonical transcript's segments into Khmer, persists one `Translation` row per segment (first writes to the Phase 4 `translations` table), re-run replaces via a simple delete-then-insert (no RESTRICT-ordering concern, unlike Phase 10's speakers), no-transcript/zero-segments skip continues the established chain
* `GET /transcripts/{id}/translations` per ADR-0013; `transcript:get-translations` IPC proxy; the read-only transcript viewer shows each segment's Khmer translation alongside its original text (still no editing/review UI)
* Quality gates: backend `ruff`/`mypy` (canonical scope, 121 files) clean, `pytest` 300 passed; frontend `npm test` 669/669, `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): a real ffmpeg-generated video progressed through all five real stages to `completed` in under 5 seconds; because the test video has no real speech (the same unresolved environmental limitation noted at every prior phase — no TTS tool available to synthesize a real speech sample), `translation` correctly took its zero-segments skip path, not its primary translation path. Supplementary direct verification (mirroring Phase 10's technique) ran the actual production `TranslationWorker` + registry-resolved real `OllamaTranslationProvider` + real database against two real English segments — genuine batch-then-per-segment-fallback behavior triggered live, both segments translated into fluent-reading Khmer and persisted correctly. Unlike Phase 10, this verified the phase's PRIMARY path (not a fallback), the strongest verification posture of any phase since Phase 8
* A job completed this phase runs five real stages (`validate`/`extract_audio`/`speech_recognition`/`speaker_detection`/`translation`); the remaining four are still Phase 6 no-op placeholders until Phases 12+ replace them one at a time — "completed" means "translated into Khmer," not "fully processed"

## Phase 12 — Khmer Refinement

Status

✅ Complete

Deliverables

* ADR-0014: two real gaps identified before any code was written — ADR-0008's canonical `STAGE_ORDER` has no `khmer_refinement` entry (resolved by folding refinement into the existing `Stage.TRANSLATION` as a second in-stage LLM pass, the same fold-in precedent ADR-0011 set for VAD/language detection), and the Phase 4 `cache_entries` table has no payload column so part 07's "cache repeated phrases" cannot be built against it as-is (explicitly deferred to Phase 19, Performance Optimization, rather than silently dropped); `TranslationProvider` (ADR-0013) extended with `refine`/`refine_batch` rather than a new provider category, since part 08 lists none for refinement and part 23 recommends identical providers for both tasks
* **Deliberate divergence from ADR-0013**: a refinement failure gracefully degrades to the unrefined translation (the stage still completes) rather than failing the stage — unlike a translation failure, which has no usable fallback, a refinement failure still leaves a perfectly usable translation on the table
* `OllamaTranslationProvider` gains `refine`/`refine_batch` sharing the same batch-then-per-segment-fallback recovery already built for translation, via an extracted shared control-flow helper (not duplicated); an independently configurable `Settings.ollama_refinement_model` (default `qwen3:14b`, distinct from `ollama_translation_model` even though both share that default today)
* `TranslationWorker` (Phase 11) runs `translate_batch` then `refine_batch` before persisting; only the final (refined, or unrefined on graceful degrade) text is ever persisted as `Translation.translated_text` — no raw-vs-refined tracking added
* No new migration, endpoint, IPC channel, or frontend change — refinement improves the content of the existing `Translation.translated_text` field the Phase 11 read API and viewer already expose
* Quality gates: backend `ruff`/`mypy` (canonical scope, 121 files) clean, `pytest` 314 passed; no frontend changes this phase (Phase 11's 669/669 frontend gate is unaffected)
* Live check in Electron (CDP-driven): a real ffmpeg-generated video progressed through all five real stages to `completed`; because the test video has no real speech (the same unresolved environmental limitation noted at every prior phase since Phase 8), the refinement pass had nothing to run on through the live UI. Supplementary direct verification ran the actual production `TranslationWorker` + real `OllamaTranslationProvider` + real database against a real English segment — both the translation call AND the refinement call independently triggered their real per-segment fallback live against a genuinely running model, confirming the recovery mechanism works for both LLM passes; the final persisted text was the refined output (`metadata_json`: `{"translated_count": 1, "refined": true}`), proving the phase's actual contribution (the refinement pass, not just translation) works end to end
* A job completed this phase still runs five real stages — the stage boundary is unchanged from Phase 11 (refinement runs inside `translation`, not as a new stage); the remaining four stages are still Phase 6 no-op placeholders until Phases 13+ replace them one at a time

## Phase 13 — Text-to-Speech

Status

✅ Complete

Deliverables

* ADR-0015: a materially more serious provider gap than Phase 10's Pyannote token issue, surfaced to and decided by the user across two rounds of questions — part 23's recommended local provider, XTTS, does not officially support Khmer at all (17 trained languages, Khmer absent), verified directly rather than assumed; `espeak-ng` (present since Phase 9) also has no Khmer dictionary installed in this environment. Chose `facebook/mms-tts-khm` (Meta's MMS project, a Hugging Face VITS model genuinely trained on Khmer) as the sole `TTSProvider` instead, accepting its CC-BY-NC-4.0 non-commercial license as a real, recorded project-level risk that must be revisited before any commercial release
* Voice Selection (part 07 Stage 12) explicitly not built — MMS-TTS has exactly one voice, so there is nothing to select among yet; `VoiceAssignment` (Phase 4 schema) stays unwritten
* `TTSProvider` ABC (`synthesize` only, deliberately no batching — VITS has no cross-segment batching benefit unlike the LLM providers) and `MmsTtsProvider` wrapping `transformers.VitsModel`/`AutoTokenizer`, lazy lock-guarded load, CUDA→CPU fallback, mirroring `FasterWhisperProvider`'s established provider shape; `transformers==4.57.6` pinned (ships `py.typed`, no mypy override needed)
* Real `TtsWorker` replaces the Phase 6 no-op for `Stage.TTS` only (sixth of nine stages now real): synthesizes each of a transcript's translations individually, writes each to `<data_directory>/media/<video_id>/tts/<segment_id>.wav`, persists one `TtsOutput` per segment — all synthesis happens in memory before anything touches disk or the database, so a mid-batch failure leaves zero filesystem or DB trace (ADR-0015's deliberate no-graceful-degrade posture, matching ADR-0013's translation posture rather than ADR-0012's diarization posture: an incomplete dub isn't usable). A new, deliberately narrow `delete_tts_outputs_for_transcript` repository method (distinct from the existing `delete_for_transcript`) ensures a TTS re-run replaces synthesized audio without ever touching the `Translation` rows that produced it
* `GET /transcripts/{id}/tts-outputs` per ADR-0015, reusing ADR-0010's base64 asset-delivery convention exactly; `transcript:get-tts-outputs` IPC proxy; the read-only transcript viewer gains an inline native `<audio controls>` player per segment with a synthesized output — still read-only, no re-synthesis/voice-selection UI
* Quality gates: backend `ruff`/`mypy` (canonical scope, 125 files) clean, `pytest` 344 passed; frontend `npm test` 687/687 (up from 669), `tsc -b` clean, oxlint clean (pre-existing `button.tsx` warning only)
* Live check in Electron (CDP-driven): a real ffmpeg-generated video progressed through all six real stages to `completed`; because the test video has no real speech (the same unresolved environmental limitation noted at every prior phase since Phase 8), the `tts` stage's real synthesis path never engaged through the live UI. Supplementary direct verification ran the actual production `TtsWorker` + real `MmsTtsProvider` + real database against a real English segment's translation — genuine Khmer audio was synthesized and written to a real WAV file, confirmed valid via `ffprobe` (16 kHz mono PCM, plausible duration); additionally verified the new API endpoint end-to-end via `TestClient` against that real file, confirming the base64 response decoded back to byte-for-byte the exact same audio — proof the full real path (synthesis → persistence → API serialization) works, not just one layer in isolation
* A job completed this phase runs six real stages (`validate`/`extract_audio`/`speech_recognition`/`speaker_detection`/`translation`/`tts`); the remaining three (`audio_alignment`/`rendering`/`export`) are still Phase 6 no-op placeholders until later phases replace them one at a time — "completed" means "dubbed into Khmer speech (single voice, no timing alignment yet)," not "fully processed"

---

## Phase 14 — Timeline Editor

Status

✅ Complete (at a scope narrower than the milestone name — see below)

Deliverables

* **Delivered a translation review & correct workflow, not a multi-track editor.** A full drag/split/merge timeline with a synced video-player preview remains unbuilt; that remaining scope is tracked as a Low Priority `TASKS.md` item (`Timeline preview-strip thumbnails ... deferred further, to whichever future phase builds that`) rather than a numbered phase of its own, since ROADMAP.md v2.0's phase numbering is canonical and not renumbered here — revisit and schedule the full editor explicitly if/when it's needed, rather than assuming Phase 14 covers it. Brainstormed into a written design spec, then a full TDD plan, then executed via subagent-driven development (fresh implementer + fresh reviewer subagent per task, plus a final whole-branch review before merge) — a different process than every prior phase's hand-planned work-package cycle. Full reasoning: `docs/superpowers/specs/2026-07-08-translation-review-design.md`
* `PATCH /transcripts/translations/{id}`: correct a segment's Khmer translation text or mark it reviewed, mirroring the existing `PATCH /projects/{id}` partial-update convention exactly. Editing the text deletes that segment's existing synthesized TTS audio in the same transaction (a new narrow `delete_tts_outputs_for_translation` repository method, scoped to one translation rather than a whole transcript) — re-running the `tts` queue stage remains the only way to resynthesize; no on-demand re-synthesis endpoint was built this phase
* Full Electron IPC proxy for the new endpoint, following the established per-endpoint pattern (no generic passthrough exists in this app)
* Frontend: `useUpdateTranslation` (invalidate-on-success only, matching every other mutation hook in this app), `useVideoWaveform` (derives ADR-0010's waveform peaks from the already-fetched video assets, no new network request), a new SVG `WaveformViewer` (not `<canvas>` — this frontend's test suite has no canvas-mocking dependency), and `EditableSegmentList` (an editable evolution of the existing read-only segment list)
* The pre-existing, previously-empty "Timeline" nav entry/page (scaffolded early, never filled in — discovered only during plan-writing, not brainstorming) becomes a video list; a new nested route `/timeline/:videoId` is the actual review editor. No new nav entry was added
* Explicitly deferred to a later phase: editing source English text or segment timing, a real multi-track drag/split/merge timeline, a synced video-player preview, click-to-seek on the waveform, search/replace, and on-demand re-synthesis
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (up from 16; one new instance of an already-established untyped-test-JSON idiom, zero new problem classes), `pytest` 351 passed; frontend `npm test` 722/722 (up from 721), `tsc -b` clean
* The final whole-branch review (run on the most capable available model, after all 10 tasks were individually reviewed clean) caught one real bug no per-task review could have: `WaveformViewer` scaled bar heights assuming 8-bit PCM samples, but the backend actually emits signed 16-bit PCM peaks, so every real-audio waveform rendered as a solid block rather than a silhouette. Fixed and re-reviewed clean before merge — full narrative in `TASKS.md`'s Current Sprint Notes

---

## Phase 15 — Audio Synchronization

Status

✅ Complete

Deliverables

* Replaces the `Stage.AUDIO_ALIGNMENT` no-op placeholder (ADR-0008's reserved 7th of 9 pipeline stages) with a real worker: conservatively stretches or compresses each segment's already-synthesized Khmer TTS audio toward its original segment duration via ffmpeg's `atempo` filter, pads with trailing silence if still short, never truncates if still long. Backend-only — no new schema, `Settings`, API endpoint, or IPC channel. Full reasoning: `docs/superpowers/specs/2026-07-09-audio-synchronization-design.md`
* `align_audio` (`infrastructure/ffmpeg/audio_alignment.py`): computes `atempo`'s speed multiplier as `actual_duration_ms / target_duration_ms` (a formula bug — the reverse — was caught and fixed during plan-writing itself, before any implementation, then independently re-verified three more times across both task review and the final whole-branch review), clamped to ±15%; returns a `within_ceiling` flag rather than ever truncating audio
* `AudioAlignmentWorker` aligns each segment independently toward its own `start_ms`/`end_ms` window (no cross-segment cascading), refines that segment's existing `TtsOutput` row in place on success (mirroring Phase 12's in-place `Translation.translated_text` refinement), and gracefully degrades per segment on failure — logs a warning, leaves that segment's audio untouched, the stage itself always completes (Phase 12's posture, not Phase 13's TTS all-or-nothing posture)
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (same set as Phase 14, zero new), `pytest` 367 passed (up from 351); no frontend surface this phase
* The final whole-branch review returned zero Critical/Important findings — the first phase since this subagent-driven-development process began (Phase 14) not to need a post-review fix cycle before merge

---

## Phase 16 — Rendering Pipeline

Status

✅ Complete

Deliverables

* Replaces the `Stage.RENDERING` no-op placeholder (ADR-0008's 8th of 9 pipeline stages) with a real worker producing a playable dubbed MP4: assembles the Khmer dub track from each segment's aligned `TtsOutput` audio (`adelay`/`amix` over a silent base, `loudnorm` to −16 LUFS, 48 kHz), re-encodes the source video with that track as AAC — `h264_nvenc` when a real test-encode probe succeeds, automatic `libx264` fallback otherwise — validates the output via ffprobe (container, video+audio streams, duration within ±1000 ms), and persists exactly one `RenderJob` row per job (replacement posture, first writer of the Phase 4 `render_jobs` table). All design rulings in ADR-0016; Khmer-voice-only mix and MP4-only container are the documented v1 scope, with subtitle generation, other containers/formats, and `render.completed` SSE explicitly deferred to a future export-stage phase
* All-or-nothing failure posture (`RENDER_FAILED`, non-retryable — the in-worker NVENC→CPU fallback already absorbs the transient GPU class); skip chain for not-yet-processed videos; warn-and-omit tolerance for segments missing synthesized audio
* `GET /jobs/{job_id}/render-jobs` read API (metadata only — deliberately not ADR-0010's base64 convention), IPC data proxy, and a Queue-page render-output summary (encoder, preset, duration, selectable output path) on completed jobs
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (zero new), `pytest` 429 passed (up from 367); frontend 745 tests (up from 722), `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only)
* Live checks: direct-component verification ran the REAL full path — genuine MMS-TTS Khmer synthesis → real alignment → real render — producing an ffprobe-valid MP4 with the Khmer speech audible in the decoded dub track, encoded by real `h264_nvenc` on this machine's RTX 4070 (the first phase whose preferred hardware path ran for real, in both the test suite and the live check); CDP-driven live check verified the new IPC surface end to end against the running app

---

## Phase 17 — Asset Management

Status

✅ Complete

Deliverables

* Scope assembled from explicit deferrals (the phase has no IMPLEMENTATION_SPEC counterpart or handbook section; ADR-0017 records the derivation): project thumbnails — deferred by name since Phase 5 — and parts 09/22's temporary-file cleanup policy. Timeline preview strips deferred again (nothing consumes them; no real timeline exists) and no Assets page added (parts 13/21 define none).
* Project thumbnails (first writer of Phase 4's `projects.thumbnail_path`, as `render_jobs` was in Phase 16): a project's thumbnail is its newest imported video's existing thumbnail asset — reuse, no new ffmpeg work. `import_videos` assigns it atomically alongside each thumbnail asset row; `delete_video` recomputes it idempotently (newest remaining, or NULL). `GET /projects/{id}/thumbnail` delivers the bytes via ADR-0010's base64 convention with null-content success for thumbnail-less projects and dangling paths; IPC data proxy + Project Library card image (64px slot mirroring the video row's, muted placeholder fallback) complete the surface, with the video import/delete mutations invalidating the new thumbnail query family.
* Derived-media cleanup (`cleanup_derived_media`, resolving the Phase 15 orphaned-`tts/`-WAV item): keep-set resolved FIRST from live `Asset`/`RenderJob`/`TtsOutput` rows across all the video's transcripts, then only pattern-matched orphans strictly inside the video's own media directory are removed (superseded `tts/*.wav`, stray `*.stretched.wav`, prior-run rendering diagnostics); symlinks never followed, every failure logged and swallowed, invoked by the rendering worker after success persistence only, skippable via the new `Settings.preserve_intermediate_media` flag. The disjointness proof and the graceful-degrade proof (a `TtsOutput` still pointing into `tts/` survives the pattern) are dedicated tests.
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (zero new), `pytest` 450 passed (up from 429); frontend 766 tests (up from 745), `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only).
* Live checks: CDP-driven end-to-end pass — project created over live IPC, thumbnail null before import, real video imported, thumbnail then present as a genuine JPEG (magic-bytes verified) with the Projects page rendering the real `data:image/jpeg;base64` `<img>`; separate direct-component check proved the cleanup keep-set guarantees against a real media tree outside pytest.

---

## Phase 18 — Export

Status

✅ Complete

Deliverables

* **The pipeline is complete: all nine ADR-0008 stages now run real workers.** The `ExportWorker` (the last no-op, placeholder since Phase 6) generates six subtitle files per video — SRT + VTT in original/khmer/bilingual modes (pure builders in `infrastructure/subtitles.py`, UTF-8 without BOM, real Khmer content, never truncated) — under `media/<video_id>/export/`, persisted as the first `asset_type='subtitle'` rows with replacement posture (new narrow `delete_subtitle_assets_for_video`); untranslated segments degrade to original text with a warning; read-back validation precedes persistence; failures report the new non-retryable `EXPORT_FAILED`. The scheduler emits part 20's `render.completed` `{jobId, videoId}` when a job's export stage completes (design rulings in ADR-0018).
* User export: `POST /videos/{video_id}/export` produces chosen deliverables into a validated user folder with per-artifact partial success — MP4 byte copy, MOV/MKV remux (`-c copy`, new `remux.py`), WAV/MP3 dub-audio extraction (new `audio_export.py`, 48 kHz), subtitle copies as `<stem>.<mode>.<ext>`; every artifact ffprobe/read-back validated before being reported successful; `EXPORT_NOT_READY` (409) without a completed render; `EXPORT_DESTINATION_INVALID` (422) for rejected destinations; exported files never tracked as Asset rows.
* ExportPage (replacing the Phase 2 placeholder): active-project gate, per-video render readiness (not-ready shown disabled with a hint), artifact checkboxes, subtitle-mode picker, destination via the existing directory-picker flow, per-artifact results. `render.completed` is the ninth whitelisted bridge event, exposed on the preload (deliberately unconsumed this phase per ADR-0018). ASS format, re-encode options, the Export Wizard dialog, and Recent Exports deferred.
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (zero new), `pytest` 517 passed (up from 450); frontend 825 tests (up from 766), `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only).
* Live checks: direct-component verification ran the REAL path — six subtitle files with genuine Khmer content and Asset rows from the real `ExportWorker`, then all seven artifacts exported into a real folder and individually validated (ffprobe: h264/aac MP4, remuxed MOV/MKV, 48 kHz PCM WAV; Khmer content in the copied SRT/VTT). CDP live check verified the export IPC surface end to end through the running app (`EXPORT_NOT_READY` 409 envelope, client-side destination rejection, and the ExportPage rendering the imported video disabled-with-hint after a real UI project-open click).

---

## Phase 19 — Settings & Provider Management

Status

✅ Complete

Deliverables

* **A whitelisted, typed settings layer over the Phase 4 `settings` table (its first writer, ADR-0019).** A code-driven registry (`backend/app/config/settings_registry.py`) declares the eleven backend-consumed whitelisted keys (queue tuning, provider model/device fields, `preserve_intermediate_media`) plus the one frontend-only `ui_theme`. `GET /settings` reports every key's effective value, source (`default`/`database`/`environment`), type, and `requires_restart`; `PATCH /settings` upserts a partial map (atomic, `null` resets, 422 `UNKNOWN_SETTING_KEY`/`INVALID_SETTING_VALUE`). Global-scope DB overrides are validated and applied onto the process-wide `Settings` object once at startup, before the engine or any provider is constructed — env vars still win via `model_fields_set`. Backend-consumed keys take effect on next launch; `ui_theme` is the one live exception (`requires_restart: false`), consumed directly by the renderer.
* **Provider management API**: `GET /providers` lists the four registered providers (speech/diarization/translation/tts) by id/name/category — metadata only, structurally proven never to trigger a model load. `GET /providers/health` and `POST /providers/test` run the providers' existing on-demand `health_check()`s (verified directly: none of the four real implementations load a model as a side effect of a health check). Unknown `provider_id` → 404 `PROVIDER_NOT_FOUND`.
* **The Settings page** (replacing the Phase 2 placeholder) with all six part 21 tabs — General (read-only app/backend info), Appearance (theme picker; `ui_theme` applied live as a `dark` class on the document root, `system` resolving and tracking `prefers-color-scheme`), Providers (list + health/test actions + the seven model/device fields), Queue (retry/concurrency tuning), Rendering (`preserve_intermediate_media`; the render preset itself stays fixed, deferred), Advanced (raw whitelisted key/value list + per-key reset-to-default). A shared restart-note indicator renders wherever a displayed setting's `requires_restart` is true. `settings:get`/`settings:update` and three provider data-proxy IPC channels, following this project's established accepted-extension convention. No `provider.health` push event exists or was built — the handbook lists one, but no ADR ever committed to it and provider health is on-demand only by design; the Providers tab polls via explicit Refresh/Test actions instead.
* Cloud providers and their secure-key-storage prerequisite (deferred by ADR-0011/0012/0013 to this phase, under the pre-insertion numbering) are re-deferred again, explicitly: the project stays local-first this phase, with no cloud credentials to store. Keyboard shortcuts deferred again (pending since Phase 5; no shortcut infrastructure yet).
* Quality gates: backend `ruff` clean, `mypy` 18 pre-existing/verified-benign errors (204 files, zero new), `pytest` 554 passed (up from 517); frontend `npm test` 955/955 passed (up from 825), `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only), zero jest-dom matchers.
* Live check: CDP-driven pass through the real running app (fresh `build:electron`, `KHMERDUB_PORT=8016`) — the Settings page rendered all six tabs; the Providers tab listed the four real providers with genuine `health_check()` results (Ollama reachable, `status: ok` across all four) and a single-provider Test action re-ran cleanly; changing `queue_max_retries` via a real input and clicking Save persisted to the actual `settings` table (verified directly against `GET /settings`: `source: "database"`) with the restart note rendered; toggling the Appearance tab's theme radios flipped `document.documentElement`'s `dark` class live, with no restart, confirming the `ui_theme` live-apply path end to end. Test values were reset to defaults after the check.

---

## Phase 20 — Performance Optimization

Status

✅ Complete

Deliverables

* **Real GPU/VRAM-aware scheduling and provider idle-unload (ADR-0020 WP-1).** `TorchGpuResourceManager` (`torch.cuda.mem_get_info()`, permissive when CUDA/`torch` is unavailable) replaces the `AlwaysAvailableGpuResourceManager` dead stub and now gates BOTH the AI slot (previously fully ungated by any resource check) and the render slot (alongside its pre-existing CPU/RAM/disk gate) in `scheduler.py`. `ProviderIdleUnloader` releases a stage's provider via its own `shutdown()` after a configurable idle window with no active stage for that category (never mid-run); Ollama/`TRANSLATION` is deliberately excluded — its `shutdown()` has no reload path. `GET /system/metrics` reports a CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency snapshot, composed from the same process-wide resource-manager instances the scheduler itself gates on.
* **Phrase cache for the translation stage (ADR-0020 WP-2).** An additive `cache_entries.payload` column (Phase 4 schema, the exact gap ADR-0014 named and deferred to this phase) makes the table usable for the first time. `TranslationWorker`'s translate and in-stage refine passes are each cache-aware per segment: a cache hit skips the LLM call for that segment, a miss subset is still submitted as one batched provider call, and a refine-pass provider failure degrades only the segments that actually missed the cache — genuinely cached refined text is kept regardless. 30-day TTL; an expired entry is treated as a miss without being deleted.
* **The real Dashboard page (ADR-0020 WP-3)**, replacing the Phase 2 placeholder: recent projects and queue activity reuse the existing `useProjects`/`useQueueStatus` queries and the Queue page's own `QueueStatusPanel` component (no duplicated data-fetching); system health is backed by a new poll-based `useSystemMetrics` hook (5s interval) — the first poll-based query in this codebase, since `GET /system/metrics` has no push event. Null/unavailable resource figures render an explicit caption rather than a misleading zero.
* Quality gates: backend `ruff` clean, canonical `mypy` (`backend.app`-scoped) zero new errors, `pytest` 581 passed (up from 554); frontend `npm test` 977/977 passed (up from 955), `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only), zero jest-dom matchers.
* Live check: CDP-driven pass through the real running app (fresh `build:electron`, `KHMERDUB_PORT=8016`) — a real sidebar click navigated to the Dashboard page, which rendered genuine data across all three panels: recent projects from the real database, real queue-status counts matching the Queue page, and real system health (CPU load 19% via `os.getloadavg()`, RAM/disk free via the stdlib checks, and genuine GPU/VRAM figures — 7.5 GB free of 7.6 GB — from this machine's real RTX 4070 via `torch.cuda.mem_get_info()`), plus real provider-latency rows derived from this database's own prior live-check history. A direct-component script separately confirmed `ProviderIdleUnloader` against a REAL (not fake-double) `FasterWhisperProvider` instance correctly withholds `shutdown()` within the idle window and calls it cleanly once the window elapses, and re-confirmed `TorchGpuResourceManager`'s real hardware query and threshold gating outside the HTTP/UI layer.

## Phase 21 — Testing & Quality Assurance

Status

✅ Complete

Deliverables

* **GitHub Actions CI (ADR-0021 WP-1).** `.github/workflows/ci.yml`, triggered on push to `main` and on `pull_request`, mirrors the existing local backend/frontend quality gates exactly — this project had no CI at all before this phase, despite a real `git remote` existing. Backend job: `ruff`, canonical bare `mypy`, `pytest` with coverage, then a new `scripts/check_coverage.py` gate. Frontend job: `tsc -b`, `oxlint`, `vitest` with coverage, both builds.
* **Per-layer coverage enforcement, measured AND enforced as a CI-failing gate, not just reported.** Backend buckets (domain ≥90%/application ≥85%/infrastructure ≥75%, the latter folding `providers`/`workers`/`api`/`config` together) computed from `coverage.py`'s JSON report by `scripts/check_coverage.py`; frontend `src/**` ≥70% on all four Vitest-v8 metrics via `vitest.config.ts`'s built-in thresholds. Real measured coverage cleared every threshold with margin on the first check: backend domain 100%, application 95.0%, infrastructure 95.3%; frontend 90.3% lines/82.4% branches/90.2% functions/90.3% statements.
* **Three targeted scenario test suites (ADR-0021 WP-2) for handbook part 14 gaps not already covered**, all driving already-real production code rather than adding new production logic: `test_process_restart_recovery.py` covers `run_startup_recovery()` (wired into `app.main`'s lifespan since an earlier phase, but had zero test coverage anywhere before this phase); `test_low_disk_space.py` drives `StdlibResourceManager`'s real render-slot disk-space gate (ADR-0020) end to end through a real `Scheduler`; `test_provider_outage_recovery.py` drives `RetryPolicy`'s real classification/requeue path end to end through the scheduler with a local `_FlakyWorker` test double. No production bugs found in any of the three targets.
* **A real, reproducible test flake found and fixed post-merge**: the two provider-outage tests polled `Job.status` to detect "settlement," but `Scheduler._mark_failed()` writes `status='failed'` to the DB *before* `_finish_failed()` decides whether to auto-requeue a retryable attempt — a transient window a poll could observe and mistake for terminal. Reproduced directly (~1 in 5 runs failed), fixed by settling on the event stream instead (the unambiguous `job.completed` event, or the `(max_retries + 1)`-th `job.failed` event), verified with 20 consecutive clean runs plus full-suite reruns.
* **A manual QA checklist** (`docs/engineering/testing/manual-qa-checklist.md`, 21 items), converting handbook part 14's Manual Testing/Release Checklist prose into an actual reusable checklist for future phase closures and the eventual Phase 25 release gate.
* Deliberately deferred, not built (confirmed with the user during brainstorming, recorded in ADR-0021 and TASKS.md Low Priority): frontend E2E automation via Playwright against the real Electron app, and a curated benchmark media dataset with human-graded AI output quality validation — both open-ended, ongoing investments better suited to their own initiative than a single phase's checklist.
* Quality gates: backend `ruff` clean, canonical `mypy` (`backend.app`-scoped) zero new errors, `pytest` 595 passed (up from 581); frontend `npm test` 977/977 passed, `tsc -b` clean, Vite + Electron builds, oxlint clean (pre-existing warning only) — verified locally AND via the new CI workflow itself.

## Phase 22 — Plugin System

Status

✅ Complete

Deliverables

* **Plugin SDK Roadmap Version 1 (ADR-0022), delivered as a single work package.** `registry.py`'s own module docstring had cited "ADR-0011: no manifests, no plugin discovery, no hot-swap — Phases 18/21" since Phase 8; neither of those phases delivered it, so it landed here. Third-party code can now provide Speech/Translation/TTS providers that register through the existing `ProviderRegistry` via a manifest, without touching core pipeline code, exactly as the engineering handbook's Plugin SDK Roadmap (part 16) described.
* **Filesystem plugin discovery.** `backend/app/providers/plugin_manifest.py` + `plugin_loader.py`: each subdirectory of `<data_directory>/plugins/` is one plugin — a `manifest.toml` (`name`/`version`/`provider_type`/`entry_point`/`minimum_sdk_version`) plus a local Python module. `PLUGIN_SDK_VERSION` (`1.0.0`) gates compatibility via ordinary semver-tuple comparison. `entry_point` (`"module:ClassName"`) is dynamically imported via `importlib.util.spec_from_file_location` — no `sys.path` mutation, no pip install required. Discovery is read-only (never creates the directory) and cached per-path (not a bare no-arg cache, to stay test-isolation-safe).
* **Explicit opt-in activation, not auto-replace-on-discovery.** A new whitelisted `Settings.enabled_plugins` (comma-separated `str` — Phase 19's settings-registry whitelist only supports `bool | int | str`, a real gap caught and corrected during plan-writing before any code existed) is the only thing that makes a discovered, validated plugin actually replace its category's built-in provider in `default_provider_registry()`. Zero plugins present or enabled leaves pre-Phase-22 behavior byte-for-byte unchanged. Two enabled plugins naming the same category is a hard `PluginConfigurationError`, checked once at app startup so a real conflict fails at boot, not on the first pipeline run.
* **Skip-and-continue failure handling.** A plugin that fails manifest validation, the SDK-version gate, import, or ABC compliance is recorded with a human-readable reason and simply excluded — the app boots normally on built-in providers only. `GET /api/v1/plugins` (read-only, no mutation endpoint — enabling remains a `Settings` change via the existing Phase 19 settings API) surfaces every discovered plugin's identity and status (`loaded`/`disabled`/`failed`) for diagnosis.
* **Deliberately out of scope this phase** (confirmed with the user across six scope calls during brainstorming, recorded in ADR-0022 and TASKS.md Low Priority): Diarization plugin support (the handbook's v1 list only names Speech/Translation/TTS); any runtime sandboxing/permission enforcement beyond manifest validation and the version gate (plugin signing remains a stated "future version" per the handbook); a frontend/Settings-tab UI (backend + the one read endpoint only); passing plugin-specific configuration through the manifest (a plugin needing its own config reads `get_settings()` directly).
* Quality gates: backend `ruff` clean, canonical `mypy` (`backend.app`-scoped) zero new errors, `pytest` 634 passed (up from 595, run twice for stability); zero frontend files touched — a backend-only phase, matching Phase 15's precedent, so no CDP live check was performed (nothing user-facing changed).

## Phase 23 — Packaging & Auto Update

Status

✅ Complete

Deliverables

* **A real, working Linux AppImage (ADR-0023), delivering packaging only — auto-update entirely deferred.** The milestone keeps its existing name per this project's standing rule against renaming a phase even when delivered scope is narrower (precedent: Phase 14 "Timeline Editor"). Before this phase, the backend was spawned via `uv run --extra dev python -m uvicorn ...` — a pure development mechanism requiring `uv`, Python 3.13, and this repository's full source checkout on the machine, with no path to running it any other way.
* **A relocatable, CUDA-enabled bundled Python runtime.** `scripts/build_python_runtime.sh` copies `uv`'s managed standalone CPython 3.13 build wholesale — not a `uv venv`, which would symlink into `uv`'s shared python cache and break once relocated — and installs this project's core (non-dev) dependencies, CUDA torch included, directly into its own site-packages. Verified genuinely portable by copying the built runtime to an unrelated path and re-importing `torch` from there.
* **Packaged-mode spawn config.** `createShellConfig(isPackaged, userDataDir?, resourcesPath?)` branches: dev keeps the existing `uv run` spawn unchanged; packaged mode spawns the bundled interpreter directly, with `KHMERDUB_DATA_DIRECTORY`/`KHMERDUB_LOG_DIRECTORY` env vars sourced from `app.getPath("userData")` (an AppImage mount is read-only, so the dev-tree-relative defaults can't be used). `BackendSpawnConfig` gained a small `env` field to thread these through at all.
* **`electron-builder` packaging + CI.** Bundles the Python runtime AND the backend's own application source (`backend/app/`, `alembic.ini`, `migrations/`) as `extraResources`, plus `electron/package.json` (the `"type": "commonjs"` marker the compiled main process needs, since the root package is ESM) in `files`. A new CI job builds and uploads the AppImage as a build artifact on every push — build-succeeds verification only, no release publish yet.
* **Migration safety needed no new code.** `create_pre_migration_backup()` (`backend/app/infrastructure/database/backup.py`) already ran unconditionally before every Alembic migration and was already tested — caught during plan-writing, before any code was dispatched, correcting an early ADR draft that had incorrectly proposed reimplementing it.
* **A real standalone launch caught five genuine bugs no unit test or code review surfaced** — one design-time gap (above) and four runtime bugs found only by actually building and launching the packaged artifact (performed personally by the lead, matching this project's established live-check tradition): a missing `electron/package.json` in the packaging `files` glob (crashed before the window opened); the backend's own source never being bundled at all (`ModuleNotFoundError: No module named 'backend'`); `KHMERDUB_DATA_DIR` being the wrong env var name throughout brainstorming, planning, and implementation (pydantic-settings needs the *exact* field name uppercased — `KHMERDUB_DATA_DIRECTORY` — verified directly, not assumed, before fixing); and `Settings.log_directory` sharing the identical read-only-mount problem as `data_directory` but never being considered in the design at all. All four fixed and re-verified against a freshly rebuilt AppImage: window opens, backend reaches healthy from the confirmed bundled interpreter (not `uv`), real data loads, clean shutdown terminates the backend too.
* **Deliberately out of scope this phase** (confirmed with the user across seven scope calls during brainstorming, recorded in ADR-0023 and TASKS.md Low Priority): Windows and macOS packaging (no real machine to verify either on); deb/rpm Linux formats; auto-update in full (electron-updater, signed metadata, rollback, delta updates); code signing.
* Quality gates: frontend `tsc -b` clean, `oxlint` clean (pre-existing warning only), `vitest` 984 passed (up from 983); zero backend Python code changes this phase.

---

## Phase 24 — Documentation Finalization

Status

✅ Complete

Deliverables

* **`README.md`**, empty until this phase, now covers project overview, shipped feature set (cross-checked against this table's completed-phase rows), install instructions for both the packaged Linux AppImage (`npm run package`) and from-source development (`uv sync --extra dev` + `npm ci` + `npm run dev:electron`, which auto-spawns the backend — no separate manual step), license, and a contributing pointer.
* **`LICENSE`** — the project's first stated license, the official verbatim PolyForm Noncommercial License 1.0.0 text (diffed byte-for-byte against `https://polyformproject.org/licenses/noncommercial/1.0.0.txt`, only the `Required Notice:` example line customized).
* **ADR-0024**: records the license decision and why — PolyForm Noncommercial 1.0.0 over CC-BY-NC-4.0 (not designed for software, per Creative Commons' own guidance, despite matching the MMS-TTS dependency's license) and over a permissive license (would misrepresent real-world usability given the MMS-TTS CC-BY-NC-4.0 constraint tracked since Phase 13/ADR-0015). Does not resolve the underlying commercial-release question — only gives it a concrete license artifact to revisit against.
* **`CONTRIBUTING.md`** — mirrors `.github/workflows/ci.yml`'s quality-gate commands exactly (verified by running each one for real this phase, not copied from memory), plus pointers to `AGENTS.md` and the coding-standards handbook part.
* **Every documented command actually run and confirmed working** this phase: `uv sync --extra dev`, `npm ci`, backend ruff/mypy, frontend `tsc -b`/`lint`, and the `package`/`dev:electron` script names confirmed present in `frontend/package.json` — not merely described.
* **Deliberately out of scope** (per the approved design spec, `docs/superpowers/specs/2026-07-14-phase24-documentation-finalization-design.md`): no changes to the internal engineering handbook, ADRs 1–23, or `docs/specifications/`; no end-user manual/feature walkthrough beyond install/run instructions; the MMS-TTS commercial-license question itself remains open, as it has since Phase 13.
* Docs-only phase: zero application code changed, quality gates unchanged from Phase 23's baseline (984 frontend / 634 backend tests untouched).

---

## Phase 25 — Release Candidate

Status

✅ Complete

Deliverables

* **A final QA + polish pass — not a public release.** No git tag, no public artifact publish, no CHANGELOG this phase (per the approved design spec, `docs/superpowers/specs/2026-07-14-phase25-release-candidate-design.md`). This is the roadmap's final phase; the actual public/commercial release decision remains a separate, not-yet-taken action.
* **Four real bugs found and fixed**, all reproduced live before being fixed, all with new regression tests (see `TASKS.md`'s Phase 25 sprint notes for full detail): (1) `pyannote.audio`/`torchaudio` import crash, fixed by upgrading to `pyannote.audio` 4.0.7; (2) **the phase's single most consequential fix** — `faster-whisper`'s CTranslate2 backend crashed on every real GPU transcription attempt (`libcublas.so.12` not found, since this project's CUDA 13 torch has no matching CTranslate2 build), fixed by bundling `nvidia-cublas-cu12`/`nvidia-cudnn-cu12` explicitly; (3) the Dashboard's Recent-Projects/Queue-Activity panels never recovered from a cold-start backend race, fixed via a previously-half-built `useBackendConnectionEvents` hook; (4) `queue_ai_concurrency`/`queue_render_concurrency` had no upper bound (`9999` was silently accepted), fixed with `le=8`/`le=32` sanity ceilings. A fifth fix (Ollama reasoning-model response parsing, two variants: inline `<think>` tags and the separate `thinking` API field) was needed to get the translation stage itself working reliably.
* **Manual QA checklist run** (21 items) against real running apps — packaged AppImage for the first three fixes, dev mode for the remainder once repeated AppImage rebuilds began failing under genuine disk/memory exhaustion late in the session (not a packaging regression — Phase 23's config is unchanged; a resource-exhaustion artifact of this session's own repeated rebuild cycles, recovered by verifying in dev mode instead, which exercises identical backend code). UI Responsiveness, Accessibility, and Settings-persistence items all pass. Keyboard Shortcuts: zero shortcuts are implemented anywhere in the frontend despite the handbook documenting several — a pre-existing documentation-only gap, not built this phase per scope discipline. Timeline/Translation-Review and Export-Wizard items were not verified this phase (the benchmark job never reached a completed state).
* **Real-content performance benchmark recorded** (`docs/benchmarks/2026-07-14-phase25-pipeline-benchmark.md`): a real 92-second video processed through 5 of 9 real pipeline stages with real timings and VRAM measurements. Also surfaced a genuine, previously-unmeasured VRAM contention observation between Ollama's keep-alive behavior and MMS-TTS's own model load (recorded as an observation, not a bug).
* **Deliberately out of scope**: the MMS-TTS commercial-license reckoning stays deferred; the full Low Priority backlog (Windows/macOS packaging, deb/rpm, auto-update, backup-retention policy, Diarization plugin category, plugin config passing, Settings "Plugins" tab, Frontend E2E) stays deferred — none of it blocks a QA/bug-fix pass.
* Quality gates: 638 backend tests (up from 634, across the pyannote/CUDA/settings/Ollama-parsing fixes), 987 frontend tests (up from 984, the Dashboard cold-start fix), zero new ruff/mypy findings.

---

# Phase Completion Rules

A phase is considered complete only when:

* All implementation tasks are finished.
* Code builds successfully.
* Tests pass.
* Documentation is updated.
* Architecture remains compliant.
* Code review is completed.
* Changes are committed.

---

# Status Legend

| Symbol | Meaning      |
| ------ | ------------ |
| ⬜      | Not Started  |
| 🟡     | In Progress  |
| 🔍     | Under Review |
| ✅      | Completed    |
| ⛔      | Blocked      |

---

# Next Milestone

None. Phase 25 was the roadmap's final phase. Remaining work is the
standing Low Priority backlog tracked in `TASKS.md` (Windows/macOS
packaging, deb/rpm, full auto-update, code signing, a backup-retention
policy, Diarization plugin category, plugin config passing, a Settings
"Plugins" tab, Frontend E2E) and any future initiative started
separately.

---

# Final Release Goal

KhmerDub Studio Version 1.0

Features

* Professional desktop application
* Queue processing
* AI-powered translation
* Natural Khmer dubbing
* Timeline editor
* GPU-accelerated rendering
* Cloud and local AI providers
* Cross-platform packaging
* Plugin-ready architecture

Release only after every roadmap milestone is complete.

**Status: every roadmap milestone (Phases 0–25) is now complete.**
This does not by itself constitute a public release — no git tag or
public artifact publish has happened. Two items remain genuinely open
before treating this as a real public/commercial release, tracked
since earlier phases and reaffirmed at Phase 25's own closure rather
than silently dropped: (1) the MMS-TTS CC-BY-NC-4.0 non-commercial
license constraint (ADR-0015, ADR-0024) must be explicitly revisited
at that point, not assumed resolved; (2) "cross-platform packaging"
above remains Linux-only in practice (Phase 23) — Windows/macOS
packaging is deferred Low Priority work, not yet delivered despite
being listed as a v1.0 feature aspiration.
