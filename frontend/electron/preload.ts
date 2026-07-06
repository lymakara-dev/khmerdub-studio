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

import { contextBridge, ipcRenderer, type IpcRendererEvent } from "electron";

import type {
  BackendConnectedEvent,
  BackendCreateProjectChannel,
  BackendDeleteProjectChannel,
  BackendDisconnectedEvent,
  BackendGetHealthChannel,
  BackendGetProjectChannel,
  BackendGetStatusChannel,
  BackendGetSystemChannel,
  BackendHttpResponse,
  BackendListProjectsChannel,
  BackendStatus,
  BackendUpdateProjectChannel,
  DialogFileResult,
  DialogFilesResult,
  DialogImportVideosChannel,
  DialogOpenProjectChannel,
  DialogSaveProjectChannel,
  DialogSelectExportFolderChannel,
  IpcResult,
  KhmerDubApi,
  ProjectCloseChannel,
  ProjectCreateChannel,
  ProjectCreatePayload,
  ProjectOpenChannel,
  ProjectSaveChannel,
  ProjectSavePayload,
  ProjectUpdatePayload,
  Unsubscribe,
} from "./ipc/contract";

const BACKEND_GET_STATUS: BackendGetStatusChannel = "backend:get-status";
const BACKEND_GET_HEALTH: BackendGetHealthChannel = "backend:get-health";
const BACKEND_GET_SYSTEM: BackendGetSystemChannel = "backend:get-system";
const BACKEND_LIST_PROJECTS: BackendListProjectsChannel = "backend:list-projects";
const BACKEND_CREATE_PROJECT: BackendCreateProjectChannel = "backend:create-project";
const BACKEND_GET_PROJECT: BackendGetProjectChannel = "backend:get-project";
const BACKEND_UPDATE_PROJECT: BackendUpdateProjectChannel = "backend:update-project";
const BACKEND_DELETE_PROJECT: BackendDeleteProjectChannel = "backend:delete-project";
const PROJECT_CREATE: ProjectCreateChannel = "project:create";
const PROJECT_OPEN: ProjectOpenChannel = "project:open";
const PROJECT_SAVE: ProjectSaveChannel = "project:save";
const PROJECT_CLOSE: ProjectCloseChannel = "project:close";
const DIALOG_OPEN_PROJECT: DialogOpenProjectChannel = "dialog:open-project";
const DIALOG_SAVE_PROJECT: DialogSaveProjectChannel = "dialog:save-project";
const DIALOG_IMPORT_VIDEOS: DialogImportVideosChannel = "dialog:import-videos";
const DIALOG_SELECT_EXPORT_FOLDER: DialogSelectExportFolderChannel =
  "dialog:select-export-folder";
const BACKEND_CONNECTED: BackendConnectedEvent = "backend.connected";
const BACKEND_DISCONNECTED: BackendDisconnectedEvent = "backend.disconnected";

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
  onBackendConnected(listener): Unsubscribe {
    return subscribe(BACKEND_CONNECTED, listener);
  },
  onBackendDisconnected(listener): Unsubscribe {
    return subscribe(BACKEND_DISCONNECTED, listener);
  },
};

contextBridge.exposeInMainWorld("khmerdub", api);
