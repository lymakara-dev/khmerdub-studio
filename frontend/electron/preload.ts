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
  IpcResult,
  KhmerDubApi,
  Unsubscribe,
} from "./ipc/contract";

const BACKEND_GET_STATUS: BackendGetStatusChannel = "backend:get-status";
const BACKEND_GET_HEALTH: BackendGetHealthChannel = "backend:get-health";
const BACKEND_GET_SYSTEM: BackendGetSystemChannel = "backend:get-system";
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
  onBackendConnected(listener): Unsubscribe {
    return subscribe(BACKEND_CONNECTED, listener);
  },
  onBackendDisconnected(listener): Unsubscribe {
    return subscribe(BACKEND_DISCONNECTED, listener);
  },
};

contextBridge.exposeInMainWorld("khmerdub", api);
