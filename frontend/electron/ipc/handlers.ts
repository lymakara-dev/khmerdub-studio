/**
 * IPC request handlers for the main process (handbook part 12).
 *
 * Every handler:
 * - validates the sender frame before doing any work,
 * - returns an {@link IpcResult} envelope with structured errors,
 * - logs failures without exposing stack traces to the renderer.
 */

import { ipcMain, type IpcMainInvokeEvent } from "electron";

import type { BackendManager } from "../backend-manager";
import type { ShellConfig } from "../config";
import { createLogger } from "../logger";
import { isAllowedNavigation } from "../window-manager";
import { IPC_CHANNELS, type BackendStatus, type IpcResult } from "./contract";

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

/** Register all main-process IPC handlers. */
export function registerIpcHandlers(config: ShellConfig, backend: BackendManager): void {
  ipcMain.handle(
    IPC_CHANNELS.backendGetStatus,
    (event): IpcResult<BackendStatus> => {
      if (!isTrustedSender(config, event)) {
        return untrustedSenderResult();
      }
      return { ok: true, data: backend.getStatus() };
    },
  );
  logger.info("IPC handlers registered");
}

/** Remove all registered handlers (used on shutdown). */
export function unregisterIpcHandlers(): void {
  ipcMain.removeHandler(IPC_CHANNELS.backendGetStatus);
}
