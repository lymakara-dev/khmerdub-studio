/**
 * Main window lifecycle (handbook part 12, Main Process; part 15, IPC
 * Security).
 *
 * Security posture (non-negotiable):
 * - contextIsolation: true
 * - sandbox: true
 * - nodeIntegration: false
 * - navigation locked to the application origin
 * - window.open denied
 *
 * Window bounds and the maximized flag persist across launches via
 * `userData/window-state.json` (WP-2, window state persistence).
 */

import * as path from "node:path";
import { pathToFileURL } from "node:url";

import { app, BrowserWindow, shell } from "electron";

import type { ShellConfig } from "./config";
import { createLogger } from "./logger";
import { createWindowStateStore } from "./window-state";

/** State file name under `app.getPath("userData")`. */
const WINDOW_STATE_FILE = "window-state.json";

const logger = createLogger("window");

/** Origins/URLs the renderer is allowed to display. */
export function getAllowedNavigationUrls(config: ShellConfig): readonly string[] {
  return config.isDev
    ? [config.devServerUrl]
    : [pathToFileURL(config.rendererIndexPath).toString()];
}

/** True when `url` belongs to the application shell itself. */
export function isAllowedNavigation(config: ShellConfig, url: string): boolean {
  return getAllowedNavigationUrls(config).some((allowed) => url.startsWith(allowed));
}

/** Create the main application window and load the renderer. */
export async function createMainWindow(config: ShellConfig): Promise<BrowserWindow> {
  const windowState = createWindowStateStore(
    path.join(app.getPath("userData"), WINDOW_STATE_FILE),
    config.window,
  );
  const restored = windowState.restoredState;

  const window = new BrowserWindow({
    width: restored?.width ?? config.window.width,
    height: restored?.height ?? config.window.height,
    ...(restored !== null ? { x: restored.x, y: restored.y } : {}),
    minWidth: config.window.minWidth,
    minHeight: config.window.minHeight,
    show: false,
    webPreferences: {
      preload: config.preloadPath,
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      webSecurity: true,
    },
  });

  window.once("ready-to-show", () => {
    // Maximizing before show() keeps hidden windows hidden on every
    // platform; doing it earlier can force the window visible.
    if (restored?.maximized === true) {
      window.maximize();
    }
    window.show();
  });

  windowState.track(window);

  // Deny renderer-initiated windows; open external links in the OS browser.
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https:")) {
      void shell.openExternal(url);
    } else {
      logger.warn(`Blocked window.open to: ${url}`);
    }
    return { action: "deny" };
  });

  // Lock navigation to the application shell.
  window.webContents.on("will-navigate", (event, url) => {
    if (!isAllowedNavigation(config, url)) {
      logger.warn(`Blocked navigation to: ${url}`);
      event.preventDefault();
    }
  });

  if (config.isDev) {
    logger.info(`Loading renderer from dev server: ${config.devServerUrl}`);
    await window.loadURL(config.devServerUrl);
  } else {
    logger.info(`Loading renderer from: ${config.rendererIndexPath}`);
    await window.loadFile(config.rendererIndexPath);
  }
  return window;
}
