/**
 * Electron main process entry point (handbook part 12).
 *
 * Startup sequence: launch Electron, start the FastAPI backend, wait for
 * its health check, load the renderer, surface backend state over IPC.
 * Shutdown sequence: close the backend, flush logs, then exit.
 */

import * as path from "node:path";

import { app, dialog, BrowserWindow } from "electron";

import { createActiveProjectStore } from "./active-project";
import { BackendManager } from "./backend-manager";
import { createShellConfig, type ShellConfig } from "./config";
import { IPC_EVENTS, type BackendStatus } from "./ipc/contract";
import { registerIpcHandlers, unregisterIpcHandlers } from "./ipc/handlers";
import { createLogger, flushLogs, initializeFileLogging } from "./logger";
import { installApplicationMenu } from "./menu";
import { createQueueEventForwarder } from "./queue-events";
import { SseClient } from "./sse-client";
import { createMainWindow } from "./window-manager";

const logger = createLogger("main");

// Mirror main-process logs to `userData/logs` (part 12, Logging; WP-2).
// Safe before `app.whenReady()`: `userData` resolves early and the logger
// buffers lines until the sink is available.
initializeFileLogging(path.join(app.getPath("userData"), "logs"));

// Flush any lines logged after the before-quit shutdown sequence
// completed (part 12, Shutdown: "flush logs"). flushLogs is synchronous
// and idempotent, so it is safe in this last-chance hook.
app.on("quit", () => {
  flushLogs();
});

// Single-instance lock (handbook part 12, Main Process responsibilities).
if (!app.requestSingleInstanceLock()) {
  logger.info("Another instance is already running; exiting.");
  app.quit();
} else {
  void runApplication();
}

async function runApplication(): Promise<void> {
  let config: ShellConfig;
  try {
    config = createShellConfig(
      app.isPackaged,
      app.getPath("userData"),
      process.resourcesPath,
    );
  } catch (configError) {
    const message = configError instanceof Error ? configError.message : String(configError);
    logger.error(`Configuration error: ${message}`);
    await app.whenReady();
    dialog.showErrorBox("KhmerDub Studio configuration error", message);
    app.quit();
    return;
  }

  const backend = new BackendManager(config.backend);
  // Shell-side active project state (Phase 5 WP-2; ADR-0007). Owned by
  // the composition root so future phases can read it alongside the IPC
  // handlers that mutate it.
  const activeProjects = createActiveProjectStore();
  let mainWindow: BrowserWindow | null = null;
  let quitting = false;

  // ADR-0008: the main process holds the single `GET /api/v1/events` SSE
  // connection and fans events out to the renderer over IPC. The client
  // owns its own reconnect loop (part 12, Backend Client: "Streaming
  // events"), so it is started unconditionally here — connection
  // attempts before the backend is healthy, or after it restarts, are
  // just ordinary failures the loop already retries. `getMainWindow`
  // reads the live `mainWindow` binding, not a snapshot.
  const queueEvents = new SseClient(
    { url: config.backend.eventsUrl, reconnectDelayMs: config.backend.sseReconnectDelayMs },
    createQueueEventForwarder(() => mainWindow),
  );

  // Forward backend state transitions to the renderer as documented
  // events (part 12/20: backend.connected, backend.disconnected).
  backend.onStatusChange((status: BackendStatus) => {
    const contents = mainWindow?.webContents;
    if (contents === undefined || contents.isDestroyed()) {
      return;
    }
    if (status.state === "running") {
      contents.send(IPC_EVENTS.backendConnected, status);
    } else if (status.state === "stopped" || status.state === "failed") {
      contents.send(IPC_EVENTS.backendDisconnected, status);
    }
  });

  app.on("second-instance", () => {
    if (mainWindow !== null) {
      if (mainWindow.isMinimized()) {
        mainWindow.restore();
      }
      mainWindow.focus();
    }
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") {
      app.quit();
    }
  });

  // Stop the backend before exiting (part 12, Shutdown order).
  app.on("before-quit", (event) => {
    if (quitting) {
      return;
    }
    quitting = true;
    event.preventDefault();
    void (async () => {
      try {
        // Stop the backend and the SSE bridge together (part 12,
        // Shutdown order groups "stop queue" ahead of "close backend";
        // neither `stop()` throws, so no connection or timer survives
        // this app instance).
        await Promise.all([backend.stop(), queueEvents.stop()]);
      } catch (stopError) {
        logger.error(`Backend shutdown failed: ${String(stopError)}`);
      } finally {
        unregisterIpcHandlers();
        // Part 12, Shutdown: flush logs before exiting. The `quit` hook
        // catches any stragglers logged after this point.
        flushLogs();
        app.quit();
      }
    })();
  });

  await app.whenReady();
  installApplicationMenu(config);
  registerIpcHandlers(config, backend, activeProjects);
  queueEvents.start();

  // Start the backend and open the window in parallel: the UI must not
  // block on backend startup (part 15, Startup Performance).
  const backendReady = backend.start();
  mainWindow = await createMainWindow(config);
  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      void createMainWindow(config).then((window) => {
        mainWindow = window;
        window.on("closed", () => {
          mainWindow = null;
        });
      });
    }
  });

  const status = await backendReady;
  if (status.state === "failed") {
    await showBackendRecoveryDialog(mainWindow, backend, status);
  }
}

/**
 * Recovery dialog shown when backend startup fails (part 12, Backend
 * Startup). Never includes stack traces.
 */
async function showBackendRecoveryDialog(
  window: BrowserWindow | null,
  backend: BackendManager,
  status: BackendStatus,
): Promise<void> {
  const detail = status.error?.message ?? "The backend could not be started.";
  const options = {
    type: "error" as const,
    title: "Backend unavailable",
    message: "KhmerDub Studio could not start its processing backend.",
    detail: `${detail}\n\nYou can retry, continue with the interface only, or quit.`,
    buttons: ["Retry", "Continue without backend", "Quit"],
    defaultId: 0,
    cancelId: 1,
  };
  const { response } =
    window !== null && !window.isDestroyed()
      ? await dialog.showMessageBox(window, options)
      : await dialog.showMessageBox(options);

  if (response === 0) {
    logger.info("User requested backend restart");
    const retried = await backend.start();
    if (retried.state === "failed") {
      await showBackendRecoveryDialog(window, backend, retried);
    }
  } else if (response === 2) {
    app.quit();
  } else {
    logger.warn("Continuing without a running backend at the user's request");
  }
}
