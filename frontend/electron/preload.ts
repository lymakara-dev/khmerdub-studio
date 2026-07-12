/**
 * Preload script (handbook part 12, Preload).
 *
 * Runs sandboxed with context isolation. Exposes only the minimal typed
 * `window.khmerdub` API; no Electron or Node globals ever reach the
 * renderer.
 *
 * IMPORTANT: sandboxed preload scripts cannot `require` project modules,
 * so this file must stay self-contained. Channel names are re-declared
 * here with exact literal types from the contract, which makes any drift
 * a compile-time error.
 */

import {
  contextBridge,
  ipcRenderer,
  webUtils,
  type IpcRendererEvent,
} from "electron";

import type {
  BackendConnectedEvent,
  BackendCreateProjectChannel,
  BackendDeleteProjectChannel,
  BackendDisconnectedEvent,
  BackendExportVideoChannel,
  BackendGetHealthChannel,
  BackendGetJobChannel,
  BackendGetJobLogsChannel,
  BackendGetJobRenderJobsChannel,
  BackendGetJobStagesChannel,
  BackendGetProjectChannel,
  BackendGetProjectThumbnailChannel,
  BackendGetProviderHealthChannel,
  BackendGetQueueStatusChannel,
  BackendGetStatusChannel,
  BackendGetSystemChannel,
  BackendGetSystemMetricsChannel,
  BackendHttpResponse,
  BackendListJobsChannel,
  BackendListProjectsChannel,
  BackendListProvidersChannel,
  BackendStatus,
  BackendTestProviderChannel,
  BackendUpdateProjectChannel,
  DialogFileResult,
  DialogFilesResult,
  DialogImportVideosChannel,
  DialogOpenProjectChannel,
  DialogSaveProjectChannel,
  DialogSelectExportFolderChannel,
  DialogSelectImportFolderChannel,
  IpcResult,
  JobCompletedEvent,
  JobCreatedEvent,
  JobFailedEvent,
  JobStartedEvent,
  JobStatusFilter,
  KhmerDubApi,
  ProgressUpdatedEvent,
  ProjectCloseChannel,
  ProjectCreateChannel,
  ProjectCreatePayload,
  ProjectOpenChannel,
  ProjectSaveChannel,
  ProjectSavePayload,
  ProjectUpdatePayload,
  ProviderTestPayload,
  QueueCancelChannel,
  QueuePauseChannel,
  QueueResumeChannel,
  QueueRetryChannel,
  QueueStartChannel,
  QueueUpdatedEvent,
  RenderCompletedEvent,
  SettingsGetChannel,
  SettingsUpdateChannel,
  SettingsUpdatePayload,
  StageCompletedEvent,
  StageStartedEvent,
  TranscriptGetChannel,
  TranscriptGetSegmentsChannel,
  TranscriptGetSpeakersChannel,
  TranscriptGetTranslationsChannel,
  TranscriptGetTtsOutputsChannel,
  TranscriptListChannel,
  TranscriptUpdateTranslationChannel,
  TranslationUpdatePayload,
  Unsubscribe,
  VideoDeleteChannel,
  VideoExportPayload,
  VideoFolderImportPayload,
  VideoGetAssetsChannel,
  VideoGetChannel,
  VideoImportChannel,
  VideoImportFolderChannel,
  VideoImportPayload,
  VideoListChannel,
} from "./ipc/contract";

const BACKEND_GET_STATUS: BackendGetStatusChannel = "backend:get-status";
const BACKEND_GET_HEALTH: BackendGetHealthChannel = "backend:get-health";
const BACKEND_GET_SYSTEM: BackendGetSystemChannel = "backend:get-system";
const BACKEND_GET_SYSTEM_METRICS: BackendGetSystemMetricsChannel =
  "backend:get-system-metrics";
const BACKEND_LIST_PROJECTS: BackendListProjectsChannel = "backend:list-projects";
const BACKEND_CREATE_PROJECT: BackendCreateProjectChannel = "backend:create-project";
const BACKEND_GET_PROJECT: BackendGetProjectChannel = "backend:get-project";
const BACKEND_UPDATE_PROJECT: BackendUpdateProjectChannel = "backend:update-project";
const BACKEND_DELETE_PROJECT: BackendDeleteProjectChannel = "backend:delete-project";
const BACKEND_GET_PROJECT_THUMBNAIL: BackendGetProjectThumbnailChannel =
  "backend:get-project-thumbnail";
const PROJECT_CREATE: ProjectCreateChannel = "project:create";
const PROJECT_OPEN: ProjectOpenChannel = "project:open";
const PROJECT_SAVE: ProjectSaveChannel = "project:save";
const PROJECT_CLOSE: ProjectCloseChannel = "project:close";
const QUEUE_START: QueueStartChannel = "queue:start";
const QUEUE_PAUSE: QueuePauseChannel = "queue:pause";
const QUEUE_RESUME: QueueResumeChannel = "queue:resume";
const QUEUE_CANCEL: QueueCancelChannel = "queue:cancel";
const QUEUE_RETRY: QueueRetryChannel = "queue:retry";
const BACKEND_LIST_JOBS: BackendListJobsChannel = "backend:list-jobs";
const BACKEND_GET_JOB: BackendGetJobChannel = "backend:get-job";
const BACKEND_GET_JOB_LOGS: BackendGetJobLogsChannel = "backend:get-job-logs";
const BACKEND_GET_JOB_STAGES: BackendGetJobStagesChannel = "backend:get-job-stages";
const BACKEND_GET_JOB_RENDER_JOBS: BackendGetJobRenderJobsChannel =
  "backend:get-job-render-jobs";
const BACKEND_GET_QUEUE_STATUS: BackendGetQueueStatusChannel =
  "backend:get-queue-status";
const VIDEO_IMPORT: VideoImportChannel = "video:import";
const VIDEO_IMPORT_FOLDER: VideoImportFolderChannel = "video:import-folder";
const VIDEO_LIST: VideoListChannel = "video:list";
const VIDEO_GET: VideoGetChannel = "video:get";
const VIDEO_DELETE: VideoDeleteChannel = "video:delete";
const VIDEO_GET_ASSETS: VideoGetAssetsChannel = "video:get-assets";
const BACKEND_EXPORT_VIDEO: BackendExportVideoChannel = "backend:export-video";
const TRANSCRIPT_LIST: TranscriptListChannel = "transcript:list";
const TRANSCRIPT_GET: TranscriptGetChannel = "transcript:get";
const TRANSCRIPT_GET_SEGMENTS: TranscriptGetSegmentsChannel =
  "transcript:get-segments";
const TRANSCRIPT_GET_SPEAKERS: TranscriptGetSpeakersChannel =
  "transcript:get-speakers";
const TRANSCRIPT_GET_TRANSLATIONS: TranscriptGetTranslationsChannel =
  "transcript:get-translations";
const TRANSCRIPT_GET_TTS_OUTPUTS: TranscriptGetTtsOutputsChannel =
  "transcript:get-tts-outputs";
const TRANSCRIPT_UPDATE_TRANSLATION: TranscriptUpdateTranslationChannel =
  "transcript:update-translation";
const SETTINGS_GET: SettingsGetChannel = "settings:get";
const SETTINGS_UPDATE: SettingsUpdateChannel = "settings:update";
const BACKEND_LIST_PROVIDERS: BackendListProvidersChannel =
  "backend:list-providers";
const BACKEND_GET_PROVIDER_HEALTH: BackendGetProviderHealthChannel =
  "backend:get-provider-health";
const BACKEND_TEST_PROVIDER: BackendTestProviderChannel =
  "backend:test-provider";
const DIALOG_OPEN_PROJECT: DialogOpenProjectChannel = "dialog:open-project";
const DIALOG_SAVE_PROJECT: DialogSaveProjectChannel = "dialog:save-project";
const DIALOG_IMPORT_VIDEOS: DialogImportVideosChannel = "dialog:import-videos";
const DIALOG_SELECT_EXPORT_FOLDER: DialogSelectExportFolderChannel =
  "dialog:select-export-folder";
const DIALOG_SELECT_IMPORT_FOLDER: DialogSelectImportFolderChannel =
  "dialog:select-import-folder";
const BACKEND_CONNECTED: BackendConnectedEvent = "backend.connected";
const BACKEND_DISCONNECTED: BackendDisconnectedEvent = "backend.disconnected";
const QUEUE_UPDATED: QueueUpdatedEvent = "queue.updated";
const JOB_CREATED: JobCreatedEvent = "job.created";
const JOB_STARTED: JobStartedEvent = "job.started";
const JOB_COMPLETED: JobCompletedEvent = "job.completed";
const JOB_FAILED: JobFailedEvent = "job.failed";
const STAGE_STARTED: StageStartedEvent = "stage.started";
const STAGE_COMPLETED: StageCompletedEvent = "stage.completed";
const PROGRESS_UPDATED: ProgressUpdatedEvent = "progress.updated";
const RENDER_COMPLETED: RenderCompletedEvent = "render.completed";

function subscribe(
  channel: BackendConnectedEvent | BackendDisconnectedEvent,
  listener: (status: BackendStatus) => void,
): Unsubscribe {
  const handler = (_event: IpcRendererEvent, status: BackendStatus): void => {
    listener(status);
  };
  ipcRenderer.on(channel, handler);
  return () => {
    ipcRenderer.removeListener(channel, handler);
  };
}

/**
 * Subscribe to one of the nine part 20 pipeline events — ADR-0008's
 * eight queue engine events plus ADR-0018's `render.completed`.
 * Payloads are forwarded unvalidated, matching the `backend:*` data
 * proxies — Zod validation stays in the renderer service layer.
 */
function subscribeQueueEvent(
  channel:
    | QueueUpdatedEvent
    | JobCreatedEvent
    | JobStartedEvent
    | JobCompletedEvent
    | JobFailedEvent
    | StageStartedEvent
    | StageCompletedEvent
    | ProgressUpdatedEvent
    | RenderCompletedEvent,
  listener: (payload: unknown) => void,
): Unsubscribe {
  const handler = (_event: IpcRendererEvent, payload: unknown): void => {
    listener(payload);
  };
  ipcRenderer.on(channel, handler);
  return () => {
    ipcRenderer.removeListener(channel, handler);
  };
}

const api: KhmerDubApi = {
  getBackendStatus(): Promise<IpcResult<BackendStatus>> {
    return ipcRenderer.invoke(BACKEND_GET_STATUS) as Promise<IpcResult<BackendStatus>>;
  },
  getHealth(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_HEALTH) as Promise<IpcResult<BackendHttpResponse>>;
  },
  getSystem(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_SYSTEM) as Promise<IpcResult<BackendHttpResponse>>;
  },
  getSystemMetrics(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_GET_SYSTEM_METRICS,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  // Project data proxies (part 20, /projects): raw part 20 envelopes;
  // Zod validation stays in the renderer service layer.
  listProjectRecords(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_LIST_PROJECTS,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  createProjectRecord(
    payload: ProjectCreatePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_CREATE_PROJECT,
      payload,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  getProjectRecord(projectId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_GET_PROJECT,
      projectId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  updateProjectRecord(
    projectId: string,
    updates: ProjectUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_UPDATE_PROJECT,
      projectId,
      updates,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  deleteProjectRecord(projectId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_DELETE_PROJECT,
      projectId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  // Project thumbnail data proxy (Phase 17 WP-3; ADR-0017 via ADR-0010's
  // base64 convention). Raw envelope; Zod stays in the renderer services.
  getProjectThumbnail(projectId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      BACKEND_GET_PROJECT_THUMBNAIL,
      projectId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  // Project shell commands (part 20, project:*; ADR-0007 semantics).
  createProject(payload: ProjectCreatePayload): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      PROJECT_CREATE,
      payload,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  openProject(projectId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      PROJECT_OPEN,
      projectId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  saveProject(
    projectId: string,
    edits: ProjectSavePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      PROJECT_SAVE,
      projectId,
      edits,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  closeProject(): Promise<IpcResult<null>> {
    return ipcRenderer.invoke(PROJECT_CLOSE) as Promise<IpcResult<null>>;
  },
  // Queue action commands (part 20, queue:*; WP-3).
  startJob(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(QUEUE_START, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  pauseJob(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(QUEUE_PAUSE, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  resumeJob(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(QUEUE_RESUME, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  cancelJob(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(QUEUE_CANCEL, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  retryJob(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(QUEUE_RETRY, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  // Job / queue-status data proxies (part 20, /jobs, /queue/status; WP-3).
  listJobRecords(
    statusFilter?: JobStatusFilter,
  ): Promise<IpcResult<BackendHttpResponse>> {
    const args = statusFilter === undefined ? [] : [statusFilter];
    return ipcRenderer.invoke(BACKEND_LIST_JOBS, ...args) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getJobRecord(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_JOB, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getJobLogs(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_JOB_LOGS, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getJobStages(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_JOB_STAGES, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getJobRenderJobs(jobId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_JOB_RENDER_JOBS, jobId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getQueueStatus(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_QUEUE_STATUS) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  // Video import commands (part 20, /videos; ADR-0009; Phase 7 WP-3).
  importVideos(payload: VideoImportPayload): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_IMPORT, payload) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  importVideoFolder(
    payload: VideoFolderImportPayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_IMPORT_FOLDER, payload) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  listVideos(projectId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_LIST, projectId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getVideo(videoId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_GET, videoId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  deleteVideo(videoId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_DELETE, videoId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getVideoAssets(videoId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(VIDEO_GET_ASSETS, videoId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  // User export data proxy (part 20, /videos/{id}/export; ADR-0018;
  // Phase 18 WP-3). Raw part 20 envelope; Zod stays in the renderer
  // service layer.
  exportVideo(
    videoId: string,
    payload: VideoExportPayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_EXPORT_VIDEO, videoId, payload) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  // Transcript data proxies (part 20, /transcripts; ADR-0011; WP-4).
  listTranscripts(videoId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(TRANSCRIPT_LIST, videoId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getTranscript(transcriptId: string): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(TRANSCRIPT_GET, transcriptId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getTranscriptSegments(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(TRANSCRIPT_GET_SEGMENTS, transcriptId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getTranscriptSpeakers(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(TRANSCRIPT_GET_SPEAKERS, transcriptId) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getTranscriptTranslations(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      TRANSCRIPT_GET_TRANSLATIONS,
      transcriptId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  getTranscriptTtsOutputs(
    transcriptId: string,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      TRANSCRIPT_GET_TTS_OUTPUTS,
      transcriptId,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  updateTranslation(
    translationId: string,
    updates: TranslationUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(
      TRANSCRIPT_UPDATE_TRANSLATION,
      translationId,
      updates,
    ) as Promise<IpcResult<BackendHttpResponse>>;
  },
  // Settings commands (part 20, settings:*; ADR-0019; WP-3).
  getSettings(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(SETTINGS_GET) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  updateSettings(
    payload: SettingsUpdatePayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(SETTINGS_UPDATE, payload) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  // Provider data proxies (part 20, /providers; ADR-0019; WP-3).
  listProviders(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_LIST_PROVIDERS) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  getProviderHealth(): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_GET_PROVIDER_HEALTH) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  testProvider(
    payload: ProviderTestPayload,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return ipcRenderer.invoke(BACKEND_TEST_PROVIDER, payload) as Promise<
      IpcResult<BackendHttpResponse>
    >;
  },
  /**
   * Drag-and-drop path resolution (Phase 7 WP-3): the renderer's
   * dropped `File` objects carry no usable path, so each is resolved
   * through Electron's `webUtils.getPathForFile` here in the preload —
   * the supported mechanism (`File.path` was removed). A `File` not
   * backed by a disk file resolves to `null` (getPathForFile returns ""
   * for in-memory Files and throws for non-File values). The resulting
   * strings stay untrusted until `video:import` revalidates them in the
   * main process.
   */
  resolveDroppedFiles(files: readonly File[]): readonly (string | null)[] {
    return files.map((file) => {
      try {
        const resolved = webUtils.getPathForFile(file);
        return resolved.length === 0 ? null : resolved;
      } catch {
        return null;
      }
    });
  },
  // Native file dialogs (part 12, File Dialogs). Zero-argument by
  // design; the main process returns sanitized paths or a cancel marker.
  showOpenProjectDialog(): Promise<IpcResult<DialogFileResult>> {
    return ipcRenderer.invoke(DIALOG_OPEN_PROJECT) as Promise<IpcResult<DialogFileResult>>;
  },
  showSaveProjectDialog(): Promise<IpcResult<DialogFileResult>> {
    return ipcRenderer.invoke(DIALOG_SAVE_PROJECT) as Promise<IpcResult<DialogFileResult>>;
  },
  showImportVideosDialog(): Promise<IpcResult<DialogFilesResult>> {
    return ipcRenderer.invoke(DIALOG_IMPORT_VIDEOS) as Promise<IpcResult<DialogFilesResult>>;
  },
  showExportFolderDialog(): Promise<IpcResult<DialogFileResult>> {
    return ipcRenderer.invoke(
      DIALOG_SELECT_EXPORT_FOLDER,
    ) as Promise<IpcResult<DialogFileResult>>;
  },
  showImportFolderDialog(): Promise<IpcResult<DialogFileResult>> {
    return ipcRenderer.invoke(
      DIALOG_SELECT_IMPORT_FOLDER,
    ) as Promise<IpcResult<DialogFileResult>>;
  },
  onBackendConnected(listener): Unsubscribe {
    return subscribe(BACKEND_CONNECTED, listener);
  },
  onBackendDisconnected(listener): Unsubscribe {
    return subscribe(BACKEND_DISCONNECTED, listener);
  },
  // ADR-0008 read-only queue engine events (part 20, IPC Events; WP-3).
  onQueueUpdated(listener): Unsubscribe {
    return subscribeQueueEvent(QUEUE_UPDATED, listener);
  },
  onJobCreated(listener): Unsubscribe {
    return subscribeQueueEvent(JOB_CREATED, listener);
  },
  onJobStarted(listener): Unsubscribe {
    return subscribeQueueEvent(JOB_STARTED, listener);
  },
  onJobCompleted(listener): Unsubscribe {
    return subscribeQueueEvent(JOB_COMPLETED, listener);
  },
  onJobFailed(listener): Unsubscribe {
    return subscribeQueueEvent(JOB_FAILED, listener);
  },
  onStageStarted(listener): Unsubscribe {
    return subscribeQueueEvent(STAGE_STARTED, listener);
  },
  onStageCompleted(listener): Unsubscribe {
    return subscribeQueueEvent(STAGE_COMPLETED, listener);
  },
  onProgressUpdated(listener): Unsubscribe {
    return subscribeQueueEvent(PROGRESS_UPDATED, listener);
  },
  // ADR-0018's render.completed — the ninth forwarded event (Phase 18).
  onRenderCompleted(listener): Unsubscribe {
    return subscribeQueueEvent(RENDER_COMPLETED, listener);
  },
};

contextBridge.exposeInMainWorld("khmerdub", api);
