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
  BackendDisconnectedEvent,
  BackendGetHealthChannel,
  BackendGetStatusChannel,
  BackendGetSystemChannel,
  BackendHttpResponse,
  BackendStatus,
  DialogFileResult,
  DialogFilesResult,
  DialogImportVideosChannel,
  DialogOpenProjectChannel,
  DialogSaveProjectChannel,
  DialogSelectExportFolderChannel,
  IpcResult,
  KhmerDubApi,
  Unsubscribe,
} from "./ipc/contract";

const BACKEND_GET_STATUS: BackendGetStatusChannel = "backend:get-status";
const BACKEND_GET_HEALTH: BackendGetHealthChannel = "backend:get-health";
const BACKEND_GET_SYSTEM: BackendGetSystemChannel = "backend:get-system";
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
