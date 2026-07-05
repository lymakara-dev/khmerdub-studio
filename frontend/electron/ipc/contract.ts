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
  projectCreate: "project:create",
  projectOpen: "project:open",
  projectSave: "project:save",
  projectClose: "project:close",
  queueStart: "queue:start",
  queuePause: "queue:pause",
  queueResume: "queue:resume",
  queueCancel: "queue:cancel",
  settingsGet: "settings:get",
  settingsUpdate: "settings:update",
  logsStream: "logs:stream",
  progressSubscribe: "progress:subscribe",
  /** Returns the current {@link BackendStatus} snapshot. */
  backendGetStatus: "backend:get-status",
  /** Proxies `GET /api/v1/health`; returns the raw backend envelope. */
  backendGetHealth: "backend:get-health",
  /** Proxies `GET /api/v1/system`; returns the raw backend envelope. */
  backendGetSystem: "backend:get-system",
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
} as const;

export type IpcChannel = (typeof IPC_CHANNELS)[keyof typeof IPC_CHANNELS];

/**
 * Event channels (main -> renderer) per handbook parts 12 and 20.
 * Events are read-only; the renderer subscribes once during startup.
 */
export const IPC_EVENTS = {
  backendConnected: "backend.connected",
  backendDisconnected: "backend.disconnected",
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
export type DialogOpenProjectChannel = typeof IPC_CHANNELS.dialogOpenProject;
export type DialogSaveProjectChannel = typeof IPC_CHANNELS.dialogSaveProject;
export type DialogImportVideosChannel = typeof IPC_CHANNELS.dialogImportVideos;
export type DialogSelectExportFolderChannel =
  typeof IPC_CHANNELS.dialogSelectExportFolder;
export type BackendConnectedEvent = typeof IPC_EVENTS.backendConnected;
export type BackendDisconnectedEvent = typeof IPC_EVENTS.backendDisconnected;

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
   * Show the Open Project native dialog (part 12, File Dialogs).
   * Named `show…Dialog` because it only picks a path; the reserved
   * `project:open` channel will perform the actual open in a later phase.
   */
  showOpenProjectDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Show the Save Project native dialog; picks a destination path. */
  showSaveProjectDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Show the Import Videos native dialog (multi-select). */
  showImportVideosDialog(): Promise<IpcResult<DialogFilesResult>>;
  /** Show the Export Folder native dialog; picks a directory. */
  showExportFolderDialog(): Promise<IpcResult<DialogFileResult>>;
  /** Fired when the backend passes its health check. */
  onBackendConnected(listener: (status: BackendStatus) => void): Unsubscribe;
  /** Fired when the backend stops or fails. */
  onBackendDisconnected(listener: (status: BackendStatus) => void): Unsubscribe;
}
