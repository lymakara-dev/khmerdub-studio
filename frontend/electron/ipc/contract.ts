/**
 * Typed IPC contract shared by the main process, the preload script, and
 * the renderer. Channel names follow Engineering Handbook part 12
 * (`namespace:action` for commands, dotted names for events) and part 20
 * (IPC Channels / IPC Events).
 *
 * This module contains types and string constants only. It must never
 * import Electron or Node.js so the renderer can safely consume the types.
 */

/** Structured IPC error per handbook part 12 (Error Model). */
export interface IpcError {
  code: string;
  message: string;
  details?: unknown;
  recoverable: boolean;
}

/** Envelope returned by every request/response IPC channel. */
export type IpcResult<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly error: IpcError };

/** Lifecycle states of the managed FastAPI backend process. */
export type BackendState = "starting" | "running" | "stopped" | "failed";

/** Snapshot of the backend process reported to the renderer. */
export interface BackendStatus {
  state: BackendState;
  /** Base URL of the backend HTTP API, e.g. `http://127.0.0.1:8000`. */
  baseUrl: string;
  /** Present when `state` is `failed`. Never contains stack traces. */
  error?: IpcError;
}

/**
 * Raw backend HTTP response proxied over IPC (part 12, Backend Client).
 *
 * The main process performs the HTTP request and forwards the backend's
 * JSON body — the part 20 success/error envelope — untouched. Envelope
 * and payload validation (Zod) deliberately stays in the renderer
 * service layer; the main process handles transport only. The HTTP
 * status and `X-Request-ID` header travel alongside the payload so the
 * renderer keeps its diagnostics regardless of transport.
 */
export interface BackendHttpResponse {
  /** HTTP status code returned by the backend. */
  status: number;
  /** `X-Request-ID` correlation header when present. */
  requestId?: string;
  /** Raw JSON body: the unvalidated part 20 envelope. */
  payload: unknown;
}

/**
 * Payload for `project:create` and `backend:create-project` (part 20,
 * POST /projects; ADR-0007: a project is a name plus a root directory).
 * Field names match the backend wire format because the payload is
 * forwarded to the REST endpoint as-is.
 */
export interface ProjectCreatePayload {
  readonly name: string;
  readonly root_path: string;
  readonly description?: string | null;
}

/**
 * Partial update for `backend:update-project` (PATCH /projects/{id}).
 * `mark_opened` is the ADR-0007 recency trigger: the backend stamps
 * `last_opened_at` with its own clock; clients never supply a timestamp.
 * `description: null` clears the description.
 */
export interface ProjectUpdatePayload {
  readonly name?: string;
  readonly description?: string | null;
  readonly mark_opened?: boolean;
}

/**
 * Partial update for `transcript:update-translation` (Phase 14 review
 * workflow; `PATCH /api/v1/transcripts/translations/{id}`). Editing
 * `translated_text` invalidates any existing synthesized audio for the
 * segment server-side.
 */
export interface TranslationUpdatePayload {
  readonly translated_text?: string;
  readonly reviewed?: boolean;
}

/**
 * Pending UI edits flushed by `project:save` (ADR-0007: save is an
 * explicit flush through PATCH, not a file write). Deliberately excludes
 * the `mark_opened` recency trigger — saving is not opening.
 */
export interface ProjectSavePayload {
  readonly name?: string;
  readonly description?: string | null;
}

/**
 * Partial update for `settings:update` (part 20, PATCH /settings;
 * ADR-0019). A `{key: value}` map over the whitelisted setting keys
 * (`backend/app/config/settings_registry.py`); a `null` value resets that
 * key to its default/environment value. Deliberately not a closed type —
 * the whitelist is enforced backend-side (422 `UNKNOWN_SETTING_KEY`/
 * `INVALID_SETTING_VALUE`), so the IPC layer validates value *types* only,
 * mirroring the settings API's own posture.
 */
export type SettingsUpdatePayload = Readonly<
  Record<string, boolean | number | string | null>
>;

/**
 * Payload for `backend:test-provider` (part 20, POST /providers/test;
 * ADR-0019). `provider_id` is one of the four registered provider ids
 * (`faster-whisper`, `pyannote`, `ollama`, `mms-tts`); an unknown id maps
 * to 404 `PROVIDER_NOT_FOUND` from the backend.
 */
export interface ProviderTestPayload {
  readonly provider_id: string;
}

/**
 * ADR-0008 canonical job status vocabulary, usable as the optional
 * `backend:list-jobs` filter (`GET /api/v1/jobs?status=`).
 */
export type JobStatusFilter =
  | "created"
  | "validating"
  | "waiting"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled";

/**
 * Payload for `video:import` (part 20, POST /videos/import; ADR-0009:
 * batch import with per-path outcomes). Field names match the backend
 * wire format because the payload is forwarded to the REST endpoint
 * as-is after main-process validation. Paths must be absolute; they come
 * from the Import Videos dialog, the folder walk, or drag-and-drop
 * resolution (`resolveDroppedFiles`) — never from `File.name`.
 */
export interface VideoImportPayload {
  readonly project_id: string;
  readonly paths: readonly string[];
}

/**
 * Payload for `video:import-folder` (Phase 7 WP-3): the main process
 * recursively collects part 09's supported video extensions under
 * `directory` and submits them as one `POST /videos/import` batch — the
 * same import path as `video:import`.
 */
export interface VideoFolderImportPayload {
  readonly project_id: string;
  readonly directory: string;
}

/**
 * The seven user-export deliverables (ADR-0018): a copy of the rendered
 * MP4, MOV/MKV remuxes (`-c copy`, never re-encoded), WAV/MP3 dub-audio
 * extractions, and copies of the export stage's subtitle files.
 */
export type ExportArtifact = "mp4" | "mov" | "mkv" | "wav" | "mp3" | "srt" | "vtt";

/**
 * Subtitle content modes produced by the export stage (ADR-0018;
 * parts 09/22): the original transcript text, the Khmer translation, or
 * both lines per cue. Selects which mode-named file the `srt`/`vtt`
 * artifacts copy. The backend defaults to `khmer` when omitted.
 */
export type SubtitleMode = "original" | "khmer" | "bilingual";

/**
 * Payload for `backend:export-video` (part 20, POST /videos/{id}/export;
 * ADR-0018 user export). Field names match the backend wire format
 * because the payload is forwarded to the REST endpoint as-is after
 * main-process validation, exactly like {@link VideoImportPayload}.
 * `destination_path` must be an absolute directory; the backend
 * revalidates it per part 15 (exists, writable, no traversal).
 */
export interface VideoExportPayload {
  readonly destination_path: string;
  readonly artifacts: readonly ExportArtifact[];
  readonly subtitle_mode?: SubtitleMode;
}

/**
 * Result of a native dialog returning at most one path (part 12, File
 * Dialogs). The renderer receives either a cancellation marker or a
 * sanitized absolute path — never file contents.
 */
export type DialogFileResult =
  | { readonly cancelled: true }
  | { readonly cancelled: false; readonly path: string };

/**
 * Result of a multi-select native dialog (part 12, File Dialogs). Paths
 * are sanitized absolute paths; the array is never empty when
 * `cancelled` is `false`.
 */
export type DialogFilesResult =
  | { readonly cancelled: true }
  | { readonly cancelled: false; readonly paths: readonly string[] };

/**
 * Command channels defined by handbook parts 12 and 20.
 *
 * Only the channels required by the current phase have registered
 * handlers; the remaining names are reserved contract entries so future
 * work packages implement the documented names instead of inventing new
 * ones. Payload schemas for the reserved channels are specified together
 * with their backend endpoints in later phases.
 */
export const IPC_CHANNELS = {
  // Project shell commands (part 20, IPC Channels; ADR-0007 semantics).
  /** Create a project record; proxies `POST /api/v1/projects`. */
  projectCreate: "project:create",
  /**
   * Open a project: proxies `PATCH /api/v1/projects/{id}` with the
   * `mark_opened` recency trigger and records the returned project as
   * the shell's active project.
   */
  projectOpen: "project:open",
  /** Flush pending edits; proxies `PATCH /api/v1/projects/{id}`. */
  projectSave: "project:save",
  /** Clear the shell's active project. No backend call (ADR-0007). */
  projectClose: "project:close",
  // Queue action commands (part 20, IPC Channels; WP-3): typed,
  // sender-validated proxies to the five `/api/v1/queue/*` action
  // endpoints. Every action targets one job, so the payload is a single
  // job id (part 20 names no path parameter for these routes; WP-2's
  // lead-accepted body shape is `{"job_id": "<uuid>"}`).
  /** Proxies `POST /api/v1/queue/start`. */
  queueStart: "queue:start",
  /** Proxies `POST /api/v1/queue/pause`. */
  queuePause: "queue:pause",
  /** Proxies `POST /api/v1/queue/resume`. */
  queueResume: "queue:resume",
  /** Proxies `POST /api/v1/queue/cancel`. */
  queueCancel: "queue:cancel",
  /**
   * Proxies `POST /api/v1/queue/retry`. Accepted extension (WP-3): parts
   * 12/20's `queue:*` channel lists predate WP-2's five-action queue
   * surface and name only start/pause/resume/cancel; `retry` completes
   * the set documented in the Phase 6 Definition of Done and part 20's
   * REST endpoints, following the same accepted-extension convention as
   * `backend:get-status` (Phase 2) and the project data proxies.
   */
  queueRetry: "queue:retry",
  // Settings commands (part 12/20, settings:*; ADR-0019; WP-3). Proxies
  // the two /settings REST endpoints; the raw part 20 envelope is
  // forwarded and Zod validation stays in the renderer service layer.
  /** Proxies `GET /api/v1/settings`: every whitelisted setting's
   * effective value, source, type, and `requires_restart` flag. */
  settingsGet: "settings:get",
  /**
   * Proxies `PATCH /api/v1/settings`: a partial `{key: value | null}` map
   * (`null` resets to default/environment); atomic, 422
   * `UNKNOWN_SETTING_KEY`/`INVALID_SETTING_VALUE` on bad input. Returns
   * the refreshed effective settings list.
   */
  settingsUpdate: "settings:update",
  logsStream: "logs:stream",
  progressSubscribe: "progress:subscribe",
  /** Returns the current {@link BackendStatus} snapshot. */
  backendGetStatus: "backend:get-status",
  /** Proxies `GET /api/v1/health`; returns the raw backend envelope. */
  backendGetHealth: "backend:get-health",
  /** Proxies `GET /api/v1/system`; returns the raw backend envelope. */
  backendGetSystem: "backend:get-system",
  /**
   * Proxies `GET /api/v1/system/metrics` (part 15, Monitoring; ADR-0020
   * WP-1/WP-3): a CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency
   * snapshot for the Dashboard's system health panel. Accepted extension —
   * the same convention as `backend:get-system` itself; returns the raw
   * backend envelope.
   */
  backendGetSystemMetrics: "backend:get-system-metrics",
  // Project data proxy channels (part 20, /projects). Each proxies one
  // REST endpoint through the main-process backend client and returns
  // the raw part 20 envelope; Zod validation stays in the renderer
  // service layer, exactly like backend:get-health / backend:get-system.
  /** Proxies `GET /api/v1/projects`; returns the raw backend envelope. */
  backendListProjects: "backend:list-projects",
  /** Proxies `POST /api/v1/projects`; returns the raw backend envelope. */
  backendCreateProject: "backend:create-project",
  /** Proxies `GET /api/v1/projects/{id}`; returns the raw envelope. */
  backendGetProject: "backend:get-project",
  /** Proxies `PATCH /api/v1/projects/{id}`; returns the raw envelope. */
  backendUpdateProject: "backend:update-project",
  /** Proxies `DELETE /api/v1/projects/{id}`; returns the raw envelope. */
  backendDeleteProject: "backend:delete-project",
  /**
   * Proxies `GET /api/v1/projects/{id}/thumbnail` (Phase 17 WP-3;
   * ADR-0017 "Thumbnail delivery — a narrow base64 read endpoint"): the
   * project thumbnail's raw bytes base64-encoded plus its mime type,
   * following ADR-0010's base64 convention (a 320px JPEG is small).
   * Both fields are null — success, not an error — when the project has
   * no thumbnail yet or its stored path is unreadable on disk. 404
   * `PROJECT_NOT_FOUND` for an unknown project. Raw envelope forwarded.
   */
  backendGetProjectThumbnail: "backend:get-project-thumbnail",
  // Job / queue-status data proxy channels (part 20, /jobs, /queue/status;
  // WP-3): the same per-endpoint proxy pattern as the project data
  // proxies above.
  /**
   * Proxies `GET /api/v1/jobs`, optionally filtered by an ADR-0008
   * status. Returns the raw backend envelope.
   */
  backendListJobs: "backend:list-jobs",
  /** Proxies `GET /api/v1/jobs/{id}`; returns the raw envelope. */
  backendGetJob: "backend:get-job",
  /** Proxies `GET /api/v1/jobs/{id}/logs`; returns the raw envelope. */
  backendGetJobLogs: "backend:get-job-logs",
  /** Proxies `GET /api/v1/jobs/{id}/stages`; returns the raw envelope. */
  backendGetJobStages: "backend:get-job-stages",
  /**
   * Proxies `GET /api/v1/jobs/{id}/render-jobs` (Phase 16 WP-3;
   * ADR-0016 "Read API and frontend surface"): a job's render records —
   * encoder, preset, output path, completed, duration. Metadata only:
   * deliberately NOT ADR-0010's base64 asset convention (a rendered MP4
   * is far too large to ship over IPC; the point of `output_path` is
   * that the user can find the file on disk). Raw envelope forwarded.
   */
  backendGetJobRenderJobs: "backend:get-job-render-jobs",
  /** Proxies `GET /api/v1/queue/status`; returns the raw envelope. */
  backendGetQueueStatus: "backend:get-queue-status",
  // Video import commands (part 20, /videos; ADR-0009; Phase 7 WP-3).
  // Accepted extension: parts 12/20 define the /videos endpoints but list
  // no video:* channels (part 12's preload example names importVideos()),
  // so the namespace follows the same accepted-extension convention as
  // queue:retry. Each command is a typed, sender-validated proxy; the
  // raw part 20 envelope is forwarded and Zod stays in the renderer
  // service layer (WP-4), exactly like the project/queue proxies.
  /** Proxies `POST /api/v1/videos/import` with a validated batch. */
  videoImport: "video:import",
  /**
   * Walks a directory for part 09's supported video extensions in the
   * main process, then submits one `POST /api/v1/videos/import` batch —
   * the same submission path as `video:import`.
   */
  videoImportFolder: "video:import-folder",
  /** Proxies `GET /api/v1/videos?project_id=`; returns the raw envelope. */
  videoList: "video:list",
  /** Proxies `GET /api/v1/videos/{id}`; returns the raw envelope. */
  videoGet: "video:get",
  /** Proxies `DELETE /api/v1/videos/{id}`; returns the raw envelope. */
  videoDelete: "video:delete",
  /**
   * Proxies `GET /api/v1/videos/{id}/assets` (Phase 8 WP-2; ADR-0010
   * "Asset delivery to the renderer"): returns each asset's `id`,
   * `asset_type`, and a uniform base64-encoded `content_base64` of the
   * raw file bytes, for every asset type. Raw envelope forwarded
   * unvalidated — Zod stays in the renderer service layer (WP-4).
   */
  videoGetAssets: "video:get-assets",
  /**
   * Proxies `POST /api/v1/videos/{id}/export` (Phase 18 WP-3; ADR-0018
   * user export): produces the requested deliverables into a
   * user-chosen folder on demand, reporting per-artifact success/
   * failure (ADR-0009's partial-success posture). Request-level
   * failures: 404 `VIDEO_NOT_FOUND`, 409 `EXPORT_NOT_READY` (no
   * completed render yet), 422 `EXPORT_DESTINATION_INVALID`. Raw
   * envelope forwarded; Zod stays in the renderer service layer.
   */
  backendExportVideo: "backend:export-video",
  // Transcript data proxy channels (part 20, /transcripts; ADR-0011
  // "Transcript read API"; Phase 9 WP-4). Mostly read-only — transcripts,
  // segments, speakers, and TTS outputs are pipeline-produced — following
  // the same per-endpoint proxy pattern as the project/job/video data
  // proxies. Phase 14 adds one write channel,
  // `transcript:update-translation`, for the review workflow. Raw
  // envelopes forwarded unvalidated; Zod validation lives in the
  // renderer service layer.
  /**
   * Proxies `GET /api/v1/transcripts?video_id=` (ADR-0011). Unknown video
   * id maps to `VIDEO_NOT_FOUND`; a video with no transcript yet returns
   * an empty list.
   */
  transcriptList: "transcript:list",
  /** Proxies `GET /api/v1/transcripts/{id}`; 404 `TRANSCRIPT_NOT_FOUND`. */
  transcriptGet: "transcript:get",
  /**
   * Proxies `GET /api/v1/transcripts/{id}/segments`, ordered by sequence;
   * 404 `TRANSCRIPT_NOT_FOUND`. `speaker_id` is always `null` until Phase
   * 10 (Speaker Analysis) runs.
   */
  transcriptGetSegments: "transcript:get-segments",
  /**
   * Proxies `GET /api/v1/transcripts/{id}/speakers` (ADR-0012: "Speaker
   * Analysis"), ordered by label; 404 `TRANSCRIPT_NOT_FOUND`. Empty array
   * when the `speaker_detection` stage hasn't run yet.
   */
  transcriptGetSpeakers: "transcript:get-speakers",
  /**
   * Proxies `GET /api/v1/transcripts/{id}/translations` (ADR-0013:
   * "Translation Engine"). 404 `TRANSCRIPT_NOT_FOUND`. Empty array when
   * the `translation` stage hasn't run yet.
   */
  transcriptGetTranslations: "transcript:get-translations",
  /**
   * Proxies `GET /api/v1/transcripts/{id}/tts-outputs` (ADR-0015:
   * "Text-to-Speech"). 404 `TRANSCRIPT_NOT_FOUND`. Empty array when the
   * `tts` stage hasn't run yet.
   */
  transcriptGetTtsOutputs: "transcript:get-tts-outputs",
  /**
   * Proxies `PATCH /api/v1/transcripts/translations/{id}` (Phase 14
   * review workflow). Editing `translated_text` deletes the segment's
   * existing TTS output server-side. 404 `TRANSLATION_NOT_FOUND` for an
   * unknown id.
   */
  transcriptUpdateTranslation: "transcript:update-translation",
  // Provider data proxy channels (part 20, /providers; ADR-0019; WP-3).
  // Part 12/20 name the REST endpoints but no provider:* channel list, so
  // these follow the same accepted-extension convention as the other
  // backend:* data proxies (backend:get-status, the project/job data
  // proxies): metadata-only GET /providers never triggers a model load;
  // the two health routes run the providers' existing on-demand
  // health_check()s. Raw part 20 envelopes forwarded; Zod validation
  // stays in the renderer service layer.
  /** Proxies `GET /api/v1/providers`: id/name/category, metadata only. */
  backendListProviders: "backend:list-providers",
  /** Proxies `GET /api/v1/providers/health`: health-checks all four. */
  backendGetProviderHealth: "backend:get-provider-health",
  /**
   * Proxies `POST /api/v1/providers/test` (body `{provider_id}`):
   * health-checks one provider by id. 404 `PROVIDER_NOT_FOUND` for an
   * unknown id.
   */
  backendTestProvider: "backend:test-provider",
  // Native file dialog channels (part 12, File Dialogs). Dialogs run in
  // the main process only; each channel takes no payload and returns a
  // DialogFileResult / DialogFilesResult inside the IpcResult envelope.
  /** Open Project dialog; returns one sanitized project file path. */
  dialogOpenProject: "dialog:open-project",
  /** Save Project dialog; returns one sanitized destination file path. */
  dialogSaveProject: "dialog:save-project",
  /** Import Videos dialog (multi-select); returns sanitized video paths. */
  dialogImportVideos: "dialog:import-videos",
  /** Export Folder dialog; returns one sanitized directory path. */
  dialogSelectExportFolder: "dialog:select-export-folder",
  /**
   * Folder picker for folder import (Phase 7 WP-3): returns one
   * sanitized directory path to feed `video:import-folder`. Accepted
   * extension — part 12 lists four dialogs and no folder picker for
   * import; named after `dialog:select-export-folder`.
   */
  dialogSelectImportFolder: "dialog:select-import-folder",
} as const;

export type IpcChannel = (typeof IPC_CHANNELS)[keyof typeof IPC_CHANNELS];

/**
 * Event channels (main -> renderer) per handbook parts 12 and 20.
 * Events are read-only; the renderer subscribes once during startup.
 */
export const IPC_EVENTS = {
  backendConnected: "backend.connected",
  backendDisconnected: "backend.disconnected",
  // ADR-0008 read-only queue engine events (part 20, IPC Events): the
  // main process holds the single `GET /api/v1/events` SSE connection
  // and re-publishes exactly these eight names to the renderer, unaltered
  // (WP-3). Payloads are forwarded as the backend's raw JSON — validation
  // stays in the renderer service layer, same as the `backend:*` proxies.
  /** A job's queue state changed; part 20 payload: `{ jobId, event? }`. */
  queueUpdated: "queue.updated",
  /** A job entered `created`/`validating`/`waiting`. */
  jobCreated: "job.created",
  /** A job entered `running`. */
  jobStarted: "job.started",
  /** A job reached `completed`. */
  jobCompleted: "job.completed",
  /** A job reached `failed`. */
  jobFailed: "job.failed",
  /** A pipeline stage started for a job. */
  stageStarted: "stage.started",
  /** A pipeline stage finished for a job. */
  stageCompleted: "stage.completed",
  /** Part 20 Progress Payload: jobId, stage, percentage, elapsedMs, etaMs, provider, status. */
  progressUpdated: "progress.updated",
  /**
   * The dubbed deliverable set is fully materialized (Phase 18 WP-1;
   * ADR-0018): emitted by the scheduler when a job's `export` stage —
   * the last of ADR-0008's nine — completes successfully. Payload:
   * `{ jobId, videoId }`. The ninth forwarded event.
   */
  renderCompleted: "render.completed",
} as const;

export type IpcEvent = (typeof IPC_EVENTS)[keyof typeof IPC_EVENTS];

/**
 * Exact channel-name literal types. The sandboxed preload script cannot
 * `require` project modules at runtime, so it re-declares the channel
 * strings annotated with these types; the compiler then guarantees the
 * literals stay in sync with this contract.
 */
export type BackendGetStatusChannel = typeof IPC_CHANNELS.backendGetStatus;
export type BackendGetHealthChannel = typeof IPC_CHANNELS.backendGetHealth;
export type BackendGetSystemChannel = typeof IPC_CHANNELS.backendGetSystem;
export type BackendGetSystemMetricsChannel =
  typeof IPC_CHANNELS.backendGetSystemMetrics;
export type BackendListProjectsChannel = typeof IPC_CHANNELS.backendListProjects;
export type BackendCreateProjectChannel = typeof IPC_CHANNELS.backendCreateProject;
export type BackendGetProjectChannel = typeof IPC_CHANNELS.backendGetProject;
export type BackendUpdateProjectChannel = typeof IPC_CHANNELS.backendUpdateProject;
export type BackendDeleteProjectChannel = typeof IPC_CHANNELS.backendDeleteProject;
export type BackendGetProjectThumbnailChannel =
  typeof IPC_CHANNELS.backendGetProjectThumbnail;
export type ProjectCreateChannel = typeof IPC_CHANNELS.projectCreate;
export type ProjectOpenChannel = typeof IPC_CHANNELS.projectOpen;
export type ProjectSaveChannel = typeof IPC_CHANNELS.projectSave;
export type ProjectCloseChannel = typeof IPC_CHANNELS.projectClose;
export type QueueStartChannel = typeof IPC_CHANNELS.queueStart;
export type QueuePauseChannel = typeof IPC_CHANNELS.queuePause;
export type QueueResumeChannel = typeof IPC_CHANNELS.queueResume;
export type QueueCancelChannel = typeof IPC_CHANNELS.queueCancel;
export type QueueRetryChannel = typeof IPC_CHANNELS.queueRetry;
export type BackendListJobsChannel = typeof IPC_CHANNELS.backendListJobs;
export type BackendGetJobChannel = typeof IPC_CHANNELS.backendGetJob;
export type BackendGetJobLogsChannel = typeof IPC_CHANNELS.backendGetJobLogs;
export type BackendGetJobStagesChannel = typeof IPC_CHANNELS.backendGetJobStages;
export type BackendGetJobRenderJobsChannel =
  typeof IPC_CHANNELS.backendGetJobRenderJobs;
export type BackendGetQueueStatusChannel = typeof IPC_CHANNELS.backendGetQueueStatus;
export type VideoImportChannel = typeof IPC_CHANNELS.videoImport;
export type VideoImportFolderChannel = typeof IPC_CHANNELS.videoImportFolder;
export type VideoListChannel = typeof IPC_CHANNELS.videoList;
export type VideoGetChannel = typeof IPC_CHANNELS.videoGet;
export type VideoDeleteChannel = typeof IPC_CHANNELS.videoDelete;
export type VideoGetAssetsChannel = typeof IPC_CHANNELS.videoGetAssets;
export type BackendExportVideoChannel = typeof IPC_CHANNELS.backendExportVideo;
export type TranscriptListChannel = typeof IPC_CHANNELS.transcriptList;
export type TranscriptGetChannel = typeof IPC_CHANNELS.transcriptGet;
export type TranscriptGetSegmentsChannel =
  typeof IPC_CHANNELS.transcriptGetSegments;
export type TranscriptGetSpeakersChannel =
  typeof IPC_CHANNELS.transcriptGetSpeakers;
export type TranscriptGetTranslationsChannel =
  typeof IPC_CHANNELS.transcriptGetTranslations;
export type TranscriptGetTtsOutputsChannel =
  typeof IPC_CHANNELS.transcriptGetTtsOutputs;
export type TranscriptUpdateTranslationChannel =
  typeof IPC_CHANNELS.transcriptUpdateTranslation;
export type SettingsGetChannel = typeof IPC_CHANNELS.settingsGet;
export type SettingsUpdateChannel = typeof IPC_CHANNELS.settingsUpdate;
export type BackendListProvidersChannel = typeof IPC_CHANNELS.backendListProviders;
export type BackendGetProviderHealthChannel =
  typeof IPC_CHANNELS.backendGetProviderHealth;
export type BackendTestProviderChannel = typeof IPC_CHANNELS.backendTestProvider;
export type DialogOpenProjectChannel = typeof IPC_CHANNELS.dialogOpenProject;
export type DialogSaveProjectChannel = typeof IPC_CHANNELS.dialogSaveProject;
export type DialogImportVideosChannel = typeof IPC_CHANNELS.dialogImportVideos;
export type DialogSelectExportFolderChannel =
  typeof IPC_CHANNELS.dialogSelectExportFolder;
export type DialogSelectImportFolderChannel =
  typeof IPC_CHANNELS.dialogSelectImportFolder;
export type BackendConnectedEvent = typeof IPC_EVENTS.backendConnected;
export type BackendDisconnectedEvent = typeof IPC_EVENTS.backendDisconnected;
export type QueueUpdatedEvent = typeof IPC_EVENTS.queueUpdated;
export type JobCreatedEvent = typeof IPC_EVENTS.jobCreated;
export type JobStartedEvent = typeof IPC_EVENTS.jobStarted;
export type JobCompletedEvent = typeof IPC_EVENTS.jobCompleted;
export type JobFailedEvent = typeof IPC_EVENTS.jobFailed;
export type StageStartedEvent = typeof IPC_EVENTS.stageStarted;
export type StageCompletedEvent = typeof IPC_EVENTS.stageCompleted;
export type ProgressUpdatedEvent = typeof IPC_EVENTS.progressUpdated;
export type RenderCompletedEvent = typeof IPC_EVENTS.renderCompleted;

/** Unsubscribe function returned by every event subscription. */
export type Unsubscribe = () => void;

/**
 * The minimal typed API exposed to the renderer as `window.khmerdub`.
 * Extend this interface (never the preload script ad hoc) when new
 * channels gain handlers.
 */
export interface KhmerDubApi {
  /** Current backend process status snapshot. */
  getBackendStatus(): Promise<IpcResult<BackendStatus>>;
  /** Proxy `GET /api/v1/health` through the main process. */
  getHealth(): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/system` through the main process. */
  getSystem(): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * Proxy `GET /api/v1/system/metrics` through the main process (part 15,
   * Monitoring; ADR-0020 WP-1/WP-3): the CPU/GPU/VRAM/RAM/disk/queue-
   * throughput/provider-latency snapshot backing the Dashboard's system
   * health panel.
   */
  getSystemMetrics(): Promise<IpcResult<BackendHttpResponse>>;
  // Project data proxies (part 20, /projects). "Record" names mirror
  // ADR-0007 ("projects are database records") and keep the raw REST
  // data plane distinct from the project shell commands below.
  /** Proxy `GET /api/v1/projects`; recent-first project list. */
  listProjectRecords(): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `POST /api/v1/projects`. */
  createProjectRecord(
    payload: ProjectCreatePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/projects/{id}`. */
  getProjectRecord(projectId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `PATCH /api/v1/projects/{id}`. */
  updateProjectRecord(
    projectId: string,
    updates: ProjectUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `DELETE /api/v1/projects/{id}`. */
  deleteProjectRecord(projectId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * Proxy `GET /api/v1/projects/{id}/thumbnail` (Phase 17 WP-3;
   * ADR-0017): the project thumbnail's base64 content and mime type via
   * ADR-0010's base64 convention. Null content/mime (success, not an
   * error) when the project has no thumbnail or its path is unreadable;
   * 404 `PROJECT_NOT_FOUND` for an unknown project.
   */
  getProjectThumbnail(projectId: string): Promise<IpcResult<BackendHttpResponse>>;
  // Project shell commands (part 20, project:*; ADR-0007 semantics).
  /** `project:create`: create a project record. */
  createProject(payload: ProjectCreatePayload): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `project:open`: load the project, set its recency, and record it as
   * the shell's active project (the window title follows).
   */
  openProject(projectId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `project:save`: flush pending UI edits through PATCH. */
  saveProject(
    projectId: string,
    edits: ProjectSavePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /** `project:close`: clear the shell's active project. No backend call. */
  closeProject(): Promise<IpcResult<null>>;
  // Queue action commands (part 20, queue:*; WP-3). Each proxies one
  // `/api/v1/queue/*` action for the supplied job id.
  /** `queue:start`: submit a created job for validation and queueing. */
  startJob(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `queue:pause`: ask a running job to pause after its current stage. */
  pauseJob(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `queue:resume`: resume a paused job. */
  resumeJob(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `queue:cancel`: cancel a job. */
  cancelJob(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `queue:retry`: manually requeue a failed job. */
  retryJob(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  // Job / queue-status data proxies (part 20, /jobs, /queue/status; WP-3).
  /** Proxy `GET /api/v1/jobs`, optionally filtered by status. */
  listJobRecords(
    statusFilter?: JobStatusFilter,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/jobs/{id}`. */
  getJobRecord(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/jobs/{id}/logs`. */
  getJobLogs(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/jobs/{id}/stages`. */
  getJobStages(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * Proxy `GET /api/v1/jobs/{id}/render-jobs` (Phase 16 WP-3; ADR-0016).
   * Metadata only — no base64 asset delivery; `output_path` is an
   * application-managed path the user can locate on disk.
   * 404 `JOB_NOT_FOUND` for an unknown id; empty array when the
   * `rendering` stage hasn't completed yet.
   */
  getJobRenderJobs(jobId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/queue/status`. */
  getQueueStatus(): Promise<IpcResult<BackendHttpResponse>>;
  // Video import commands (part 20, /videos; ADR-0009; Phase 7 WP-3).
  // Raw part 20 envelopes; Zod validation stays in the renderer service
  // layer (WP-4).
  /** `video:import`: submit one validated batch to POST /videos/import. */
  importVideos(payload: VideoImportPayload): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `video:import-folder`: recursively collect part 09's supported video
   * extensions under a directory (main process) and submit them as one
   * POST /videos/import batch — the same import path as `importVideos`.
   * Fails with `NO_VIDEOS_FOUND` when the folder contains no supported
   * video files and `FOLDER_UNREADABLE` when it cannot be read.
   */
  importVideoFolder(
    payload: VideoFolderImportPayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /** `video:list`: proxy `GET /api/v1/videos?project_id=`. */
  listVideos(projectId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `video:get`: proxy `GET /api/v1/videos/{id}`. */
  getVideo(videoId: string): Promise<IpcResult<BackendHttpResponse>>;
  /** `video:delete`: proxy `DELETE /api/v1/videos/{id}`. */
  deleteVideo(videoId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `video:get-assets`: proxy `GET /api/v1/videos/{id}/assets` (Phase 8
   * WP-2; ADR-0010 "Asset delivery to the renderer"). Returns the raw
   * part 20 envelope — an array of `{id, asset_type, content_base64}`
   * entries, base64 raw bytes for every asset type uniformly. Zod
   * validation and the `atob`/JSON.parse decoding stay in the renderer
   * service layer (WP-4), exactly like the other video proxies.
   */
  getVideoAssets(videoId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `backend:export-video`: proxy `POST /api/v1/videos/{id}/export`
   * (Phase 18 WP-3; ADR-0018 user export). Returns the raw part 20
   * envelope — `data.artifacts[]` with one per-artifact outcome
   * (`{artifact, success, filename, overwritten, reason}`) per
   * ADR-0009's partial-success posture. Zod validation stays in the
   * renderer service layer, exactly like the other video proxies.
   */
  exportVideo(
    videoId: string,
    payload: VideoExportPayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  // Transcript data proxies (part 20, /transcripts; ADR-0011; WP-4). Raw
  // part 20 envelopes; Zod validation stays in the renderer service layer.
  /**
   * `transcript:list`: proxy `GET /api/v1/transcripts?video_id=`. Returns
   * the raw envelope — an empty array when the video has no transcript
   * yet, `VIDEO_NOT_FOUND` for an unknown video id.
   */
  listTranscripts(videoId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:get`: proxy `GET /api/v1/transcripts/{id}`.
   * `TRANSCRIPT_NOT_FOUND` for an unknown id.
   */
  getTranscript(transcriptId: string): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:get-segments`: proxy
   * `GET /api/v1/transcripts/{id}/segments`, ordered by sequence.
   * `TRANSCRIPT_NOT_FOUND` for an unknown id.
   */
  getTranscriptSegments(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:get-speakers`: proxy
   * `GET /api/v1/transcripts/{id}/speakers`, ordered by label.
   * `TRANSCRIPT_NOT_FOUND` for an unknown id.
   */
  getTranscriptSpeakers(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:get-translations`: proxy
   * `GET /api/v1/transcripts/{id}/translations` (ADR-0013: "Translation
   * Engine"). `TRANSCRIPT_NOT_FOUND` for an unknown id. Empty array when
   * the `translation` stage hasn't run yet.
   */
  getTranscriptTranslations(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:get-tts-outputs`: proxy
   * `GET /api/v1/transcripts/{id}/tts-outputs` (ADR-0015:
   * "Text-to-Speech"). `TRANSCRIPT_NOT_FOUND` for an unknown id. Empty
   * array when the `tts` stage hasn't run yet.
   */
  getTranscriptTtsOutputs(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `transcript:update-translation`: proxy
   * `PATCH /api/v1/transcripts/translations/{id}` (Phase 14 review
   * workflow). 404 `TRANSLATION_NOT_FOUND` for an unknown id; 422
   * `VALIDATION_ERROR` for a blank `translated_text`.
   */
  updateTranslation(
    translationId: string,
    updates: TranslationUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  // Settings commands (part 20, settings:*; ADR-0019; WP-3). Raw part 20
  // envelopes; Zod validation stays in the renderer service layer.
  /**
   * `settings:get`: proxy `GET /api/v1/settings`. Every whitelisted
   * setting's effective value, source (`default`/`database`/
   * `environment`), type, and `requires_restart` flag.
   */
  getSettings(): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * `settings:update`: proxy `PATCH /api/v1/settings`. A partial
   * `{key: value | null}` map; `null` resets a key to its default/
   * environment value. Atomic — 422 `UNKNOWN_SETTING_KEY`/
   * `INVALID_SETTING_VALUE` rejects the whole request and stores
   * nothing. Returns the refreshed effective settings list.
   */
  updateSettings(
    payload: SettingsUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  // Provider data proxies (part 20, /providers; ADR-0019; WP-3).
  /** Proxy `GET /api/v1/providers`; metadata only (id/name/category),
   * never triggers a model load. */
  listProviders(): Promise<IpcResult<BackendHttpResponse>>;
  /** Proxy `GET /api/v1/providers/health`; runs all four providers'
   * existing on-demand `health_check()`s. */
  getProviderHealth(): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * Proxy `POST /api/v1/providers/test`; runs one provider's
   * `health_check()` by id. 404 `PROVIDER_NOT_FOUND` for an unknown id.
   */
  testProvider(
    payload: ProviderTestPayload,
  ): Promise<IpcResult<BackendHttpResponse>>;
  /**
   * Resolve dropped renderer `File` objects to real filesystem paths via
   * Electron's `webUtils.getPathForFile` (Phase 7 WP-3 drag-and-drop —
   * the only supported mechanism; `File.path` no longer exists and
   * `File.name` is not a path). Runs synchronously in the preload; no
   * IPC round-trip. Entries resolve to `null` when the `File` is not
   * backed by a file on disk. The returned strings are untrusted until
   * they pass main-process validation on `video:import` — the same
   * batch-submission path as the native dialog and folder import.
   */
  resolveDroppedFiles(files: readonly File[]): readonly (string | null)[];
  /**
   * Show the Open Project native dialog (part 12, File Dialogs).
   * Named `show…Dialog` because it only picks a path. Per ADR-0007
   * projects are database records, so this picker is reserved for the
   * later metadata export/import phase; `project:open` performs the
   * real open against the database.
   */
  showOpenProjectDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Show the Save Project native dialog; picks a destination path. */
  showSaveProjectDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Show the Import Videos native dialog (multi-select). */
  showImportVideosDialog(): Promise<IpcResult<DialogFilesResult>>;
  /** Show the Export Folder native dialog; picks a directory. */
  showExportFolderDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Show the folder picker for folder import; picks a directory. */
  showImportFolderDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Fired when the backend passes its health check. */
  onBackendConnected(listener: (status: BackendStatus) => void): Unsubscribe;
  /** Fired when the backend stops or fails. */
  onBackendDisconnected(listener: (status: BackendStatus) => void): Unsubscribe;
  // ADR-0008 read-only queue engine events (part 20, IPC Events; WP-3).
  // Payloads are forwarded unvalidated — the same transport-only contract
  // as the `backend:*` data proxies above; Zod validation belongs to the
  // renderer service layer that consumes these subscriptions.
  /** `queue.updated`: a job's queue state changed. */
  onQueueUpdated(listener: (payload: unknown) => void): Unsubscribe;
  /** `job.created`. */
  onJobCreated(listener: (payload: unknown) => void): Unsubscribe;
  /** `job.started`. */
  onJobStarted(listener: (payload: unknown) => void): Unsubscribe;
  /** `job.completed`. */
  onJobCompleted(listener: (payload: unknown) => void): Unsubscribe;
  /** `job.failed`. */
  onJobFailed(listener: (payload: unknown) => void): Unsubscribe;
  /** `stage.started`. */
  onStageStarted(listener: (payload: unknown) => void): Unsubscribe;
  /** `stage.completed`. */
  onStageCompleted(listener: (payload: unknown) => void): Unsubscribe;
  /** `progress.updated`: the part 20 Progress Payload. */
  onProgressUpdated(listener: (payload: unknown) => void): Unsubscribe;
  /**
   * `render.completed`: a job's export stage finished — the dubbed
   * deliverable set is fully materialized (Phase 18; ADR-0018).
   * Payload: `{ jobId, videoId }`, forwarded unvalidated like the
   * other queue engine events.
   */
  onRenderCompleted(listener: (payload: unknown) => void): Unsubscribe;
}
