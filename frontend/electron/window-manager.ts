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
 */

import { pathToFileURL } from "node:url";

import { BrowserWindow, shell } from "electron";

import type { ShellConfig } from "./config";
import { createLogger } from "./logger";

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
  const window = new BrowserWindow({
    width: config.window.width,
    height: config.window.height,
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
    window.show();
  });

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
