/**
 * Native application menu (handbook parts 13/21, Menu Bar and Keyboard
 * Shortcuts; TASKS.md WP-2).
 *
 * Menus are built from Electron roles wherever possible so every item
 * carries its standard, platform-correct keyboard accelerator and the
 * accelerator is displayed in the menu (part 21: "Display shortcuts in
 * menus"). App-specific actions (projects, queue, import/export) arrive
 * in later phases; per the sprint lead ruling this phase ships the native
 * shell menu only.
 */

import { app, dialog, BrowserWindow, Menu, type MenuItemConstructorOptions } from "electron";

import type { ShellConfig } from "./config";
import { createLogger } from "./logger";

const logger = createLogger("menu");

/**
 * Build the application menu template. Exported separately from
 * {@link installApplicationMenu} so the structure can be unit tested
 * without installing it.
 */
export function buildMenuTemplate(config: ShellConfig): MenuItemConstructorOptions[] {
  const isMac = process.platform === "darwin";

  // On macOS the first menu is the app menu, which owns About and Quit;
  // elsewhere Quit lives under File (part 13, platform conventions).
  const appMenu: MenuItemConstructorOptions[] = isMac ? [{ role: "appMenu" }] : [];

  const fileMenu: MenuItemConstructorOptions = {
    label: "File",
    submenu: isMac ? [{ role: "close" }] : [{ role: "quit" }],
  };

  // Text-editing roles are required so standard shortcuts work inside
  // renderer text fields (transcript editing arrives in later phases).
  const editMenu: MenuItemConstructorOptions = {
    label: "Edit",
    submenu: [
      { role: "undo" },
      { role: "redo" },
      { type: "separator" },
      { role: "cut" },
      { role: "copy" },
      { role: "paste" },
      { role: "selectAll" },
    ],
  };

  // Reload and DevTools are development-only; production builds expose
  // zoom controls only.
  const developmentViewItems: MenuItemConstructorOptions[] = config.isDev
    ? [{ role: "reload" }, { role: "toggleDevTools" }, { type: "separator" }]
    : [];
  const viewMenu: MenuItemConstructorOptions = {
    label: "View",
    submenu: [...developmentViewItems, { role: "resetZoom" }, { role: "zoomIn" }, { role: "zoomOut" }],
  };

  const windowMenu: MenuItemConstructorOptions = {
    label: "Window",
    submenu: isMac
      ? [{ role: "minimize" }, { role: "zoom" }, { role: "front" }]
      : [{ role: "minimize" }, { role: "close" }],
  };

  const helpMenu: MenuItemConstructorOptions = {
    role: "help",
    submenu: [
      {
        label: `About ${config.appName}`,
        click: () => {
          void showAboutDialog(config);
        },
      },
    ],
  };

  return [...appMenu, fileMenu, editMenu, viewMenu, windowMenu, helpMenu];
}

/** Install the native application menu. Call after `app.whenReady()`. */
export function installApplicationMenu(config: ShellConfig): void {
  Menu.setApplicationMenu(Menu.buildFromTemplate(buildMenuTemplate(config)));
  logger.info("Application menu installed");
}

/**
 * Show the About dialog with the app name and version (part 12: native
 * dialogs from the main process only; dialog operations logged).
 */
async function showAboutDialog(config: ShellConfig): Promise<void> {
  logger.info("About dialog opened");
  const options = {
    type: "info" as const,
    title: `About ${config.appName}`,
    message: config.appName,
    detail: `Version ${app.getVersion()}`,
    buttons: ["OK"],
  };
  const focused = BrowserWindow.getFocusedWindow();
  if (focused !== null && !focused.isDestroyed()) {
    await dialog.showMessageBox(focused, options);
  } else {
    await dialog.showMessageBox(options);
  }
}
