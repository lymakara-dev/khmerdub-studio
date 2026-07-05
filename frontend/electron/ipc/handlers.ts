/**
 * IPC request handlers for the main process (handbook part 12).
 *
 * Every handler:
 * - validates the sender frame before doing any work,
 * - returns an {@link IpcResult} envelope with structured errors,
 * - logs failures without exposing stack traces to the renderer.
 */

import { BrowserWindow, ipcMain, type IpcMainInvokeEvent } from "electron";

import { BackendHttpClient } from "../backend-client";
import type { BackendManager } from "../backend-manager";
import type { ShellConfig } from "../config";
import {
  showExportFolderDialog,
  showImportVideosDialog,
  showOpenProjectDialog,
  showSaveProjectDialog,
} from "../dialogs";
import { createLogger } from "../logger";
import { isAllowedNavigation } from "../window-manager";
import {
  IPC_CHANNELS,
  type BackendHttpResponse,
  type BackendStatus,
  type DialogFileResult,
  type DialogFilesResult,
  type IpcResult,
} from "./contract";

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
 * Validation: "Validate every payload"). The dialog channels are
 * zero-argument by design, so any supplied argument is rejected before
 * a dialog is shown.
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

/** Register all main-process IPC handlers. */
export function registerIpcHandlers(config: ShellConfig, backend: BackendManager): void {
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

  logger.info("IPC handlers registered");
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
  ipcMain.removeHandler(IPC_CHANNELS.dialogOpenProject);
  ipcMain.removeHandler(IPC_CHANNELS.dialogSaveProject);
  ipcMain.removeHandler(IPC_CHANNELS.dialogImportVideos);
  ipcMain.removeHandler(IPC_CHANNELS.dialogSelectExportFolder);
}
