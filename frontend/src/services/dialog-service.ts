import { ApiError } from "@/services/api-error";
import { getIpcApi, unwrapIpcResult } from "@/services/ipc-client";

/**
 * Renderer wrappers around the native dialog channels (handbook part 12,
 * File Dialogs). Dialogs exist only inside Electron; callers check
 * {@link isDirectoryPickerAvailable} and fall back to manual text input
 * in a plain browser.
 */

/** Whether the native directory picker can be shown (Electron only). */
export function isDirectoryPickerAvailable(): boolean {
  return getIpcApi() !== undefined;
}

/**
 * Show the native directory picker and return the chosen absolute path,
 * or `null` when the user cancels.
 *
 * Uses `showExportFolderDialog` — per the Phase 5 lead ruling it is the
 * shell's generic directory picker despite the export-oriented name
 * (naming candidate for a later phase).
 *
 * @throws ApiError when the preload API is unavailable or the main
 *   process reports a dialog failure.
 */
export async function pickDirectory(): Promise<string | null> {
  const api = getIpcApi();
  if (api === undefined) {
    // Client-side code following the established transport-error
    // convention: the picker is a desktop capability with no browser
    // equivalent, so its absence is surfaced explicitly.
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: "The native directory picker is only available in Electron.",
      recoverable: false,
    });
  }

  const result = unwrapIpcResult(await api.showExportFolderDialog());
  if (result.cancelled) {
    console.debug("dialog select-export-folder cancelled");
    return null;
  }
  console.debug("dialog select-export-folder returned a directory");
  return result.path;
}

/**
 * Show the native multi-select Import Videos dialog and return the
 * chosen absolute paths, or `null` when the user cancels.
 *
 * @throws ApiError when the preload API is unavailable or the main
 *   process reports a dialog failure.
 */
export async function pickImportVideos(): Promise<string[] | null> {
  const api = getIpcApi();
  if (api === undefined) {
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: "The native import dialog is only available in Electron.",
      recoverable: false,
    });
  }

  const result = unwrapIpcResult(await api.showImportVideosDialog());
  if (result.cancelled) {
    console.debug("dialog import-videos cancelled");
    return null;
  }
  console.debug(`dialog import-videos returned ${result.paths.length} path(s)`);
  return [...result.paths];
}

/**
 * Show the native folder picker for folder import and return the chosen
 * absolute directory, or `null` when the user cancels.
 *
 * @throws ApiError when the preload API is unavailable or the main
 *   process reports a dialog failure.
 */
export async function pickImportFolder(): Promise<string | null> {
  const api = getIpcApi();
  if (api === undefined) {
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: "The native folder picker is only available in Electron.",
      recoverable: false,
    });
  }

  const result = unwrapIpcResult(await api.showImportFolderDialog());
  if (result.cancelled) {
    console.debug("dialog select-import-folder cancelled");
    return null;
  }
  console.debug("dialog select-import-folder returned a directory");
  return result.path;
}
