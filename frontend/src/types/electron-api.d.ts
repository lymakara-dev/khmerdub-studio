/**
 * Renderer-side declaration of the typed IPC API exposed by the Electron
 * preload script (handbook part 12). The property is optional because
 * the app can also run in a plain browser during development.
 */

import type { KhmerDubApi } from "../../electron/ipc/contract";

declare global {
  interface Window {
    readonly khmerdub?: KhmerDubApi;
  }
}

export {};
