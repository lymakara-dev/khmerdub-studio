/**
 * IPC request handlers for the main process (handbook part 12).
 *
 * Every handler:
 * - validates the sender frame before doing any work,
 * - returns an {@link IpcResult} envelope with structured errors,
 * - logs failures without exposing stack traces to the renderer.
 */

import { BrowserWindow, ipcMain, type IpcMainInvokeEvent } from "electron";

import { composeWindowTitle, type ActiveProjectStore } from "../active-project";
import { BackendHttpClient } from "../backend-client";
import type { BackendManager } from "../backend-manager";
import type { ShellConfig } from "../config";
import {
  showExportFolderDialog,
  showImportFolderDialog,
  showImportVideosDialog,
  showOpenProjectDialog,
  showSaveProjectDialog,
} from "../dialogs";
import { createLogger } from "../logger";
import { collectVideoFiles } from "../video-import";
import { isAllowedNavigation } from "../window-manager";
import {
  IPC_CHANNELS,
  type BackendHttpResponse,
  type BackendStatus,
  type DialogFileResult,
  type DialogFilesResult,
  type IpcResult,
} from "./contract";
import {
  checkCreateProjectArgs,
  checkProjectIdArgs,
  checkSaveProjectArgs,
  checkUpdateProjectArgs,
  extractProjectFromEnvelope,
} from "./project-payloads";
import { checkTestProviderArgs } from "./provider-payloads";
import { checkJobIdArgs, checkListJobsArgs } from "./queue-payloads";
import { checkUpdateSettingsArgs } from "./settings-payloads";
import {
  checkListTranscriptsArgs,
  checkTranscriptIdArgs,
  checkUpdateTranslationArgs,
} from "./transcript-payloads";
import {
  checkExportVideoArgs,
  checkListVideosArgs,
  checkVideoFolderImportArgs,
  checkVideoIdArgs,
  checkVideoImportArgs,
} from "./video-payloads";

const logger = createLogger("ipc");

/** Reject requests from frames outside the application shell. */
function isTrustedSender(config: ShellConfig, event: IpcMainInvokeEvent): boolean {
  const frameUrl = event.senderFrame?.url ?? "";
  if (event.senderFrame !== event.sender.mainFrame) {
    logger.warn(`Rejected IPC from non-main frame: ${frameUrl}`);
    return false;
  }
  if (!isAllowedNavigation(config, frameUrl)) {
    logger.warn(`Rejected IPC from untrusted sender: ${frameUrl}`);
    return false;
  }
  return true;
}

function untrustedSenderResult<T>(): IpcResult<T> {
  return {
    ok: false,
    error: {
      code: "IPC_SENDER_REJECTED",
      message: "The request came from an untrusted sender.",
      recoverable: false,
    },
  };
}

/**
 * Structured rejection for unexpected payloads (part 12, Payload
 * Validation: "Validate every payload"). The dialog channels,
 * `backend:list-projects`, and `project:close` are zero-argument by
 * design, so any supplied argument is rejected before any work happens.
 */
function invalidPayloadResult<T>(channel: string): IpcResult<T> {
  logger.warn(`Rejected unexpected payload on zero-argument channel ${channel}`);
  return {
    ok: false,
    error: {
      code: "IPC_INVALID_PAYLOAD",
      message: "This channel does not accept a payload.",
      recoverable: false,
    },
  };
}

/**
 * Structured rejection for malformed payloads on channels that take
 * arguments (part 12, Payload Validation). The reason is machine-readable
 * and never contains payload values — ids and reasons only (part 15).
 */
function malformedPayloadResult<T>(channel: string, reason: string): IpcResult<T> {
  logger.warn(`Rejected malformed payload on ${channel}: ${reason}`);
  return {
    ok: false,
    error: {
      code: "IPC_INVALID_PAYLOAD",
      message: "The request payload is invalid.",
      details: { reason },
      recoverable: false,
    },
  };
}

/** True for a 2xx status: the part 20 envelope carries data, not an error. */
function isSuccessStatus(status: number): boolean {
  return status >= 200 && status < 300;
}

/** Apply `title` to every open shell window (project:open/save/close). */
function applyWindowTitle(title: string): void {
  for (const window of BrowserWindow.getAllWindows()) {
    if (!window.isDestroyed()) {
      window.setTitle(title);
    }
  }
}

/** Register all main-process IPC handlers. */
export function registerIpcHandlers(
  config: ShellConfig,
  backend: BackendManager,
  activeProjects: ActiveProjectStore,
): void {
  const client = new BackendHttpClient(config.backend);

  ipcMain.handle(
    IPC_CHANNELS.backendGetStatus,
    (event): IpcResult<BackendStatus> => {
      if (!isTrustedSender(config, event)) {
        return untrustedSenderResult();
      }
      return { ok: true, data: backend.getStatus() };
    },
  );

  // WP-4 data bridge: proxy the backend foundation endpoints. These
  // channels take no arguments, so sender validation is the complete
  // input validation (part 12); the client maps transport failures to
  // structured IpcError codes and never throws.
  ipcMain.handle(
    IPC_CHANNELS.backendGetHealth,
    (event): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      // Health timeout per part 20 (Timeouts, health: 5s).
      return client.get("/health", config.backend.healthRequestTimeoutMs);
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.backendGetSystem,
    (event): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      // General API timeout per part 20 (Timeouts, API: 30s).
      return client.get("/system", config.backend.apiRequestTimeoutMs);
    },
  );

  // ADR-0020 WP-3: CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency
  // snapshot for the Dashboard's system health panel, following the exact
  // backend:get-system pattern above (same general API timeout, no
  // arguments).
  ipcMain.handle(
    IPC_CHANNELS.backendGetSystemMetrics,
    (event): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      // General API timeout per part 20 (Timeouts, API: 30s).
      return client.get("/system/metrics", config.backend.apiRequestTimeoutMs);
    },
  );

  // Phase 5 WP-2 project data proxies (part 20, /projects): each channel
  // forwards one REST endpoint through the main-process client with the
  // part 20 API timeout (30s), following the backend:get-health /
  // backend:get-system pattern. Envelopes are forwarded raw; Zod stays
  // in the renderer service layer.
  const apiTimeoutMs = config.backend.apiRequestTimeoutMs;

  ipcMain.handle(
    IPC_CHANNELS.backendListProjects,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(invalidPayloadResult(IPC_CHANNELS.backendListProjects));
      }
      return client.get("/projects", apiTimeoutMs);
    },
  );

  registerCreateProjectHandler(config, IPC_CHANNELS.backendCreateProject, client);

  registerProjectIdHandler(config, IPC_CHANNELS.backendGetProject, (projectId) =>
    client.get(`/projects/${projectId}`, apiTimeoutMs),
  );

  ipcMain.handle(
    IPC_CHANNELS.backendUpdateProject,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkUpdateProjectArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.backendUpdateProject, check.reason),
        );
      }
      const { projectId, updates } = check.value;
      return client.patch(`/projects/${projectId}`, updates, apiTimeoutMs);
    },
  );

  registerProjectIdHandler(config, IPC_CHANNELS.backendDeleteProject, (projectId) =>
    client.delete(`/projects/${projectId}`, apiTimeoutMs),
  );

  // Phase 17 WP-3 project thumbnail data proxy (ADR-0017 "Thumbnail
  // delivery"): ADR-0010's base64 convention — the thumbnail's raw bytes
  // base64-encoded plus mime type, null content (success, not an error)
  // for a project with no thumbnail or an unreadable stored path.
  registerProjectIdHandler(
    config,
    IPC_CHANNELS.backendGetProjectThumbnail,
    (projectId) => client.get(`/projects/${projectId}/thumbnail`, apiTimeoutMs),
  );

  // Phase 5 WP-2 project shell commands (part 20, project:*) with the
  // ADR-0007 semantics ruled in TASKS.md: create = new database record;
  // open = load record + set recency + become the active project;
  // save = explicit flush of pending edits; close = clear active state.
  // Active state and the window title change only on backend success.
  registerCreateProjectHandler(config, IPC_CHANNELS.projectCreate, client);

  registerProjectIdHandler(config, IPC_CHANNELS.projectOpen, async (projectId) => {
    const result = await client.patch(
      `/projects/${projectId}`,
      { mark_opened: true },
      apiTimeoutMs,
    );
    if (!result.ok || !isSuccessStatus(result.data.status)) {
      // Forward the transport error or backend error envelope untouched;
      // the active project never changes on failure.
      logger.warn(`project:open failed for project ${projectId}`);
      return result;
    }
    const project = extractProjectFromEnvelope(result.data.payload);
    if (project === null) {
      logger.error(
        `project:open: backend success envelope carried no project (project ${projectId})`,
      );
      return {
        ok: false,
        error: {
          code: "INVALID_RESPONSE",
          message: "The backend response did not contain a project.",
          recoverable: false,
        },
      };
    }
    activeProjects.setActive({
      id: project.id,
      name: project.name,
      rootPath: project.rootPath,
    });
    applyWindowTitle(composeWindowTitle(config.appName, activeProjects.getActive()));
    logger.info(`project:open activated project ${projectId}`);
    return result;
  });

  ipcMain.handle(
    IPC_CHANNELS.projectSave,
    async (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return untrustedSenderResult();
      }
      const check = checkSaveProjectArgs(args);
      if (!check.ok) {
        return malformedPayloadResult(IPC_CHANNELS.projectSave, check.reason);
      }
      const { projectId, edits } = check.value;
      const result = await client.patch(`/projects/${projectId}`, edits, apiTimeoutMs);
      if (!result.ok || !isSuccessStatus(result.data.status)) {
        logger.warn(`project:save failed for project ${projectId}`);
        return result;
      }
      // Saving the active project may rename it: refresh the recorded
      // snapshot and the window title from the backend's response. A
      // save for a non-active project leaves shell state untouched.
      const active = activeProjects.getActive();
      const project = extractProjectFromEnvelope(result.data.payload);
      if (active !== null && project !== null && project.id === active.id) {
        activeProjects.setActive({
          id: project.id,
          name: project.name,
          rootPath: project.rootPath,
        });
        applyWindowTitle(
          composeWindowTitle(config.appName, activeProjects.getActive()),
        );
      }
      logger.info(`project:save flushed edits for project ${projectId}`);
      return result;
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.projectClose,
    (event, ...args: unknown[]): IpcResult<null> => {
      if (!isTrustedSender(config, event)) {
        return untrustedSenderResult();
      }
      if (args.length > 0) {
        return invalidPayloadResult(IPC_CHANNELS.projectClose);
      }
      activeProjects.clear();
      applyWindowTitle(composeWindowTitle(config.appName, null));
      logger.info("project:close cleared the active project");
      return { ok: true, data: null };
    },
  );

  // WP-3 queue action commands (part 20, queue:*): typed, sender-validated
  // proxies to the five `/api/v1/queue/*` action endpoints. Every action
  // targets one job; the payload is a single job id, posted as
  // `{"job_id": "<uuid>"}` (the WP-2 lead-accepted body shape — part 20
  // names these routes at the queue level with no path parameter).
  registerQueueActionHandler(config, client, IPC_CHANNELS.queueStart, "start", apiTimeoutMs);
  registerQueueActionHandler(config, client, IPC_CHANNELS.queuePause, "pause", apiTimeoutMs);
  registerQueueActionHandler(
    config,
    client,
    IPC_CHANNELS.queueResume,
    "resume",
    apiTimeoutMs,
  );
  registerQueueActionHandler(
    config,
    client,
    IPC_CHANNELS.queueCancel,
    "cancel",
    apiTimeoutMs,
  );
  registerQueueActionHandler(config, client, IPC_CHANNELS.queueRetry, "retry", apiTimeoutMs);

  // WP-3 job / queue-status data proxies (part 20, /jobs, /queue/status):
  // the same per-endpoint proxy pattern as the project data proxies above.
  ipcMain.handle(
    IPC_CHANNELS.backendListJobs,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkListJobsArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.backendListJobs, check.reason),
        );
      }
      const path = check.value === undefined ? "/jobs" : `/jobs?status=${check.value}`;
      return client.get(path, apiTimeoutMs);
    },
  );

  registerJobIdGetHandler(
    config,
    client,
    IPC_CHANNELS.backendGetJob,
    (jobId) => `/jobs/${jobId}`,
    apiTimeoutMs,
  );
  registerJobIdGetHandler(
    config,
    client,
    IPC_CHANNELS.backendGetJobLogs,
    (jobId) => `/jobs/${jobId}/logs`,
    apiTimeoutMs,
  );
  registerJobIdGetHandler(
    config,
    client,
    IPC_CHANNELS.backendGetJobStages,
    (jobId) => `/jobs/${jobId}/stages`,
    apiTimeoutMs,
  );
  // Phase 16 WP-3 render-jobs data proxy (ADR-0016): metadata only —
  // encoder, preset, output path, completed, duration — never the MP4's
  // bytes (deliberately not ADR-0010's base64 convention).
  registerJobIdGetHandler(
    config,
    client,
    IPC_CHANNELS.backendGetJobRenderJobs,
    (jobId) => `/jobs/${jobId}/render-jobs`,
    apiTimeoutMs,
  );

  ipcMain.handle(
    IPC_CHANNELS.backendGetQueueStatus,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(invalidPayloadResult(IPC_CHANNELS.backendGetQueueStatus));
      }
      return client.get("/queue/status", apiTimeoutMs);
    },
  );

  // Phase 7 WP-3 video import commands (part 20, /videos; ADR-0009):
  // typed, sender-validated proxies following the project/queue
  // conventions. Every batch — native dialog selection, folder walk, or
  // drag-and-drop resolution — funnels through postVideoImportBatch, so
  // there is exactly one submission path to POST /videos/import.
  ipcMain.handle(
    IPC_CHANNELS.videoImport,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkVideoImportArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.videoImport, check.reason),
        );
      }
      return postVideoImportBatch(
        client,
        check.value.project_id,
        check.value.paths,
        apiTimeoutMs,
      );
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.videoImportFolder,
    async (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return untrustedSenderResult();
      }
      const check = checkVideoFolderImportArgs(args);
      if (!check.ok) {
        return malformedPayloadResult(IPC_CHANNELS.videoImportFolder, check.reason);
      }
      const walk = await collectVideoFiles(check.value.directory);
      if (!walk.ok) {
        // Structured walk error (FOLDER_UNREADABLE); no path is logged.
        logger.warn(`video:import-folder walk failed: ${walk.error.code}`);
        return walk;
      }
      if (walk.value.files.length === 0) {
        // The backend batch requires at least one path; surface an
        // explicit outcome instead of a backend validation error.
        logger.info("video:import-folder found no supported video files");
        return {
          ok: false,
          error: {
            code: "NO_VIDEOS_FOUND",
            message: "The selected folder contains no supported video files.",
            recoverable: true,
          },
        };
      }
      logger.info(
        `video:import-folder submitting ${String(walk.value.files.length)} file(s)`,
      );
      return postVideoImportBatch(
        client,
        check.value.project_id,
        walk.value.files,
        apiTimeoutMs,
      );
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.videoList,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkListVideosArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.videoList, check.reason),
        );
      }
      return client.get(`/videos?project_id=${check.value}`, apiTimeoutMs);
    },
  );

  registerVideoIdHandler(config, IPC_CHANNELS.videoGet, (videoId) =>
    client.get(`/videos/${videoId}`, apiTimeoutMs),
  );

  registerVideoIdHandler(config, IPC_CHANNELS.videoDelete, (videoId) =>
    client.delete(`/videos/${videoId}`, apiTimeoutMs),
  );

  registerVideoIdHandler(config, IPC_CHANNELS.videoGetAssets, (videoId) =>
    client.get(`/videos/${videoId}/assets`, apiTimeoutMs),
  );

  // Phase 18 WP-3 user export data proxy (ADR-0018): a typed,
  // sender-validated POST proxy mirroring video:import's posture — the
  // payload is reconstructed field by field by checkExportVideoArgs, so
  // exactly the checked fields reach the backend, with the part 20 API
  // timeout (30s), the same timeout the import proxy uses. Logs the
  // artifact count only — never the destination path (part 15).
  ipcMain.handle(
    IPC_CHANNELS.backendExportVideo,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkExportVideoArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.backendExportVideo, check.reason),
        );
      }
      const { videoId, payload } = check.value;
      logger.info(
        `video export: ${String(payload.artifacts.length)} artifact(s) for video ${videoId}`,
      );
      return client.post(`/videos/${videoId}/export`, payload, apiTimeoutMs);
    },
  );

  // Phase 9 WP-4 transcript data proxies (part 20, /transcripts;
  // ADR-0011): typed, sender-validated proxies following the project/
  // job/video data-proxy conventions. `transcript:list` needs a
  // `video_id` query parameter rather than a path id, so it follows
  // `video:list`'s shape instead of `registerVideoIdHandler`'s.
  ipcMain.handle(
    IPC_CHANNELS.transcriptList,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkListTranscriptsArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.transcriptList, check.reason),
        );
      }
      return client.get(`/transcripts?video_id=${check.value}`, apiTimeoutMs);
    },
  );

  registerTranscriptIdHandler(config, IPC_CHANNELS.transcriptGet, (transcriptId) =>
    client.get(`/transcripts/${transcriptId}`, apiTimeoutMs),
  );

  registerTranscriptIdHandler(
    config,
    IPC_CHANNELS.transcriptGetSegments,
    (transcriptId) => client.get(`/transcripts/${transcriptId}/segments`, apiTimeoutMs),
  );

  registerTranscriptIdHandler(
    config,
    IPC_CHANNELS.transcriptGetSpeakers,
    (transcriptId) => client.get(`/transcripts/${transcriptId}/speakers`, apiTimeoutMs),
  );

  registerTranscriptIdHandler(
    config,
    IPC_CHANNELS.transcriptGetTranslations,
    (transcriptId) =>
      client.get(`/transcripts/${transcriptId}/translations`, apiTimeoutMs),
  );

  registerTranscriptIdHandler(
    config,
    IPC_CHANNELS.transcriptGetTtsOutputs,
    (transcriptId) =>
      client.get(`/transcripts/${transcriptId}/tts-outputs`, apiTimeoutMs),
  );

  ipcMain.handle(
    IPC_CHANNELS.transcriptUpdateTranslation,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkUpdateTranslationArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(
            IPC_CHANNELS.transcriptUpdateTranslation,
            check.reason,
          ),
        );
      }
      const { translationId, updates } = check.value;
      return client.patch(
        `/transcripts/translations/${translationId}`,
        updates,
        apiTimeoutMs,
      );
    },
  );

  // WP-3 settings commands (part 20, settings:*; ADR-0019): typed,
  // sender-validated proxies to the two /settings REST endpoints. The
  // whitelist of settable keys is enforced backend-side (422
  // UNKNOWN_SETTING_KEY/INVALID_SETTING_VALUE); this layer validates
  // shape and value types only (part 12: "Validate every payload").
  ipcMain.handle(
    IPC_CHANNELS.settingsGet,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(invalidPayloadResult(IPC_CHANNELS.settingsGet));
      }
      return client.get("/settings", apiTimeoutMs);
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.settingsUpdate,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkUpdateSettingsArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.settingsUpdate, check.reason),
        );
      }
      return client.patch("/settings", check.value, apiTimeoutMs);
    },
  );

  // WP-3 provider data proxies (part 20, /providers; ADR-0019): the same
  // per-endpoint proxy pattern as the project/job data proxies above.
  // GET /providers is metadata-only (never triggers a model load); the
  // two health routes run the providers' existing on-demand
  // health_check()s.
  ipcMain.handle(
    IPC_CHANNELS.backendListProviders,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(
          invalidPayloadResult(IPC_CHANNELS.backendListProviders),
        );
      }
      return client.get("/providers", apiTimeoutMs);
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.backendGetProviderHealth,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(
          invalidPayloadResult(IPC_CHANNELS.backendGetProviderHealth),
        );
      }
      return client.get("/providers/health", apiTimeoutMs);
    },
  );

  ipcMain.handle(
    IPC_CHANNELS.backendTestProvider,
    (event, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkTestProviderArgs(args);
      if (!check.ok) {
        return Promise.resolve(
          malformedPayloadResult(IPC_CHANNELS.backendTestProvider, check.reason),
        );
      }
      return client.post("/providers/test", check.value, apiTimeoutMs);
    },
  );

  // WP-1 native file dialogs (part 12, File Dialogs). Each handler
  // validates the sender, rejects unexpected payloads (the channels are
  // zero-argument), and parents the dialog to the focused window when
  // one exists. Sanitization and operation logging live in ../dialogs.
  registerDialogHandler(config, IPC_CHANNELS.dialogOpenProject, showOpenProjectDialog);
  registerDialogHandler(config, IPC_CHANNELS.dialogSaveProject, showSaveProjectDialog);
  registerDialogHandler(config, IPC_CHANNELS.dialogImportVideos, showImportVideosDialog);
  registerDialogHandler(
    config,
    IPC_CHANNELS.dialogSelectExportFolder,
    showExportFolderDialog,
  );
  registerDialogHandler(
    config,
    IPC_CHANNELS.dialogSelectImportFolder,
    showImportFolderDialog,
  );

  logger.info("IPC handlers registered");
}

/**
 * Register one channel whose single argument is a project id, with the
 * shared sender and payload guards (part 12). Used by the id-addressed
 * data proxies and by `project:open`.
 */
function registerProjectIdHandler(
  config: ShellConfig,
  channel: string,
  handle: (projectId: string) => Promise<IpcResult<BackendHttpResponse>>,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkProjectIdArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return handle(check.value);
    },
  );
}

/**
 * Register one queue action channel (part 20, `queue:*`): validates a
 * single job-id argument, then posts `{"job_id": jobId}` to
 * `/queue/{action}` with the part 20 API timeout.
 */
function registerQueueActionHandler(
  config: ShellConfig,
  client: BackendHttpClient,
  channel: string,
  action: string,
  apiTimeoutMs: number,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkJobIdArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return client.post(`/queue/${action}`, { job_id: check.value }, apiTimeoutMs);
    },
  );
}

/**
 * Register one channel whose single argument is a job id (part 20,
 * `/jobs/{id}` family): the shared sender and payload guards, then a GET
 * at the caller-supplied path with the part 20 API timeout.
 */
function registerJobIdGetHandler(
  config: ShellConfig,
  client: BackendHttpClient,
  channel: string,
  path: (jobId: string) => string,
  apiTimeoutMs: number,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkJobIdArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return client.get(path(check.value), apiTimeoutMs);
    },
  );
}

/**
 * Submit one validated video import batch (ADR-0009): the single
 * `POST /videos/import` submission path shared by `video:import` (native
 * dialog and drag-and-drop batches) and `video:import-folder` (folder
 * walk batches). Logs the batch size only — never the paths (part 15).
 */
function postVideoImportBatch(
  client: BackendHttpClient,
  projectId: string,
  paths: readonly string[],
  apiTimeoutMs: number,
): Promise<IpcResult<BackendHttpResponse>> {
  logger.info(
    `video import batch: ${String(paths.length)} path(s) for project ${projectId}`,
  );
  return client.post(
    "/videos/import",
    { project_id: projectId, paths },
    apiTimeoutMs,
  );
}

/**
 * Register one channel whose single argument is a video id (part 20,
 * `/videos/{id}` family): the shared sender and payload guards, then the
 * caller-supplied request.
 */
function registerVideoIdHandler(
  config: ShellConfig,
  channel: string,
  handle: (videoId: string) => Promise<IpcResult<BackendHttpResponse>>,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkVideoIdArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return handle(check.value);
    },
  );
}

/**
 * Register one channel whose single argument is a transcript id (part 20,
 * `/transcripts/{id}` family; ADR-0011): the shared sender and payload
 * guards, then the caller-supplied request.
 */
function registerTranscriptIdHandler(
  config: ShellConfig,
  channel: string,
  handle: (transcriptId: string) => Promise<IpcResult<BackendHttpResponse>>,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkTranscriptIdArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return handle(check.value);
    },
  );
}

/**
 * Register one create-project channel. `backend:create-project` (data
 * proxy) and `project:create` (part 20 shell command) share the exact
 * POST /projects semantics under ADR-0007: creating never opens, so
 * neither channel touches active-project state.
 */
function registerCreateProjectHandler(
  config: ShellConfig,
  channel: string,
  client: BackendHttpClient,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<BackendHttpResponse>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      const check = checkCreateProjectArgs(args);
      if (!check.ok) {
        return Promise.resolve(malformedPayloadResult(channel, check.reason));
      }
      return client.post("/projects", check.value, config.backend.apiRequestTimeoutMs);
    },
  );
}

/** Register one zero-argument dialog channel with the shared guards. */
function registerDialogHandler<T extends DialogFileResult | DialogFilesResult>(
  config: ShellConfig,
  channel: string,
  showDialog: (parent: BrowserWindow | null) => Promise<IpcResult<T>>,
): void {
  ipcMain.handle(
    channel,
    (event: IpcMainInvokeEvent, ...args: unknown[]): Promise<IpcResult<T>> => {
      if (!isTrustedSender(config, event)) {
        return Promise.resolve(untrustedSenderResult());
      }
      if (args.length > 0) {
        return Promise.resolve(invalidPayloadResult(channel));
      }
      return showDialog(BrowserWindow.getFocusedWindow());
    },
  );
}

/** Remove all registered handlers (used on shutdown). */
export function unregisterIpcHandlers(): void {
  ipcMain.removeHandler(IPC_CHANNELS.backendGetStatus);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetHealth);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetSystem);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetSystemMetrics);
  ipcMain.removeHandler(IPC_CHANNELS.backendListProjects);
  ipcMain.removeHandler(IPC_CHANNELS.backendCreateProject);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetProject);
  ipcMain.removeHandler(IPC_CHANNELS.backendUpdateProject);
  ipcMain.removeHandler(IPC_CHANNELS.backendDeleteProject);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetProjectThumbnail);
  ipcMain.removeHandler(IPC_CHANNELS.projectCreate);
  ipcMain.removeHandler(IPC_CHANNELS.projectOpen);
  ipcMain.removeHandler(IPC_CHANNELS.projectSave);
  ipcMain.removeHandler(IPC_CHANNELS.projectClose);
  ipcMain.removeHandler(IPC_CHANNELS.queueStart);
  ipcMain.removeHandler(IPC_CHANNELS.queuePause);
  ipcMain.removeHandler(IPC_CHANNELS.queueResume);
  ipcMain.removeHandler(IPC_CHANNELS.queueCancel);
  ipcMain.removeHandler(IPC_CHANNELS.queueRetry);
  ipcMain.removeHandler(IPC_CHANNELS.backendListJobs);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetJob);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetJobLogs);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetJobStages);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetJobRenderJobs);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetQueueStatus);
  ipcMain.removeHandler(IPC_CHANNELS.videoImport);
  ipcMain.removeHandler(IPC_CHANNELS.videoImportFolder);
  ipcMain.removeHandler(IPC_CHANNELS.videoList);
  ipcMain.removeHandler(IPC_CHANNELS.videoGet);
  ipcMain.removeHandler(IPC_CHANNELS.videoDelete);
  ipcMain.removeHandler(IPC_CHANNELS.videoGetAssets);
  ipcMain.removeHandler(IPC_CHANNELS.backendExportVideo);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptList);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptGet);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptGetSegments);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptGetSpeakers);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptGetTranslations);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptGetTtsOutputs);
  ipcMain.removeHandler(IPC_CHANNELS.transcriptUpdateTranslation);
  ipcMain.removeHandler(IPC_CHANNELS.settingsGet);
  ipcMain.removeHandler(IPC_CHANNELS.settingsUpdate);
  ipcMain.removeHandler(IPC_CHANNELS.backendListProviders);
  ipcMain.removeHandler(IPC_CHANNELS.backendGetProviderHealth);
  ipcMain.removeHandler(IPC_CHANNELS.backendTestProvider);
  ipcMain.removeHandler(IPC_CHANNELS.dialogOpenProject);
  ipcMain.removeHandler(IPC_CHANNELS.dialogSaveProject);
  ipcMain.removeHandler(IPC_CHANNELS.dialogImportVideos);
  ipcMain.removeHandler(IPC_CHANNELS.dialogSelectExportFolder);
  ipcMain.removeHandler(IPC_CHANNELS.dialogSelectImportFolder);
}
