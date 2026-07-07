/**
 * Native file dialogs for the main process (handbook part 12, File
 * Dialogs).
 *
 * The four part 12 dialogs — Open Project, Save Project, Import Videos,
 * Export Folder — are shown from the main process only. The renderer
 * receives either `{ cancelled: true }` or sanitized absolute path(s)
 * inside an {@link IpcResult}; file contents never cross IPC.
 *
 * Logging (part 12, Logging: "Dialog operations"): every operation logs
 * channel, outcome, and duration. Full user paths are never logged —
 * absolute paths embed the user's home directory and username, which
 * part 15 (Logging Security: never log personal information) forbids;
 * only path counts and rejection reasons are recorded.
 */

import {
  dialog,
  type BrowserWindow,
  type FileFilter,
  type OpenDialogOptions,
  type SaveDialogOptions,
} from "electron";
import * as path from "node:path";

import {
  IPC_CHANNELS,
  type DialogFileResult,
  type DialogFilesResult,
  type IpcChannel,
  type IpcError,
  type IpcResult,
} from "./ipc/contract";
import { createLogger } from "./logger";

const logger = createLogger("dialog");

/**
 * Project file filter.
 *
 * FLAGGED FOR LEAD RULING: no handbook document defines a project file
 * extension (searched parts 12, 15, 16, 20; part 16 "Project File
 * Compatibility" specifies contents, not an extension). Rather than
 * inventing one silently, the filter is a generic "KhmerDub Project"
 * entry that accepts any file until an extension is ruled.
 */
const PROJECT_FILTERS: readonly FileFilter[] = [
  { name: "KhmerDub Project", extensions: ["*"] },
];

/** Video filters per part 09 (Supported Input Formats). */
const VIDEO_FILTERS: readonly FileFilter[] = [
  { name: "Video Files", extensions: ["mp4", "mov", "mkv", "avi", "webm"] },
];

/** Internal normalized shape shared by open/save/directory dialogs. */
type RawDialogOutcome =
  | { readonly cancelled: true }
  | { readonly cancelled: false; readonly rawPaths: readonly string[] };

type SanitizeOutcome =
  | { readonly ok: true; readonly path: string }
  | { readonly ok: false; readonly error: IpcError };

/**
 * Sanitize a dialog-returned path (part 12, Security: "sanitize file
 * paths"; part 15, File System Security).
 *
 * Dialog results are OS-provided and normally trustworthy, but they are
 * sanitized anyway as defense in depth — the same checks then protect
 * any future caller that routes non-dialog input through this module.
 *
 * Checks performed:
 * - rejects empty strings,
 * - rejects null bytes (path truncation attacks),
 * - normalizes the path (collapses `.` / `..` segments),
 * - rejects paths that are not absolute after normalization.
 *
 * Existence is deliberately NOT checked: Save Project legitimately
 * returns a path that does not exist yet, and import media validation
 * is its own pipeline stage (part 07, Stage 1: Media Validation).
 */
export function sanitizeDialogPath(rawPath: string): SanitizeOutcome {
  if (rawPath.length === 0) {
    return { ok: false, error: pathRejected("empty") };
  }
  if (rawPath.includes("\0")) {
    return { ok: false, error: pathRejected("null-byte") };
  }
  const normalized = path.normalize(rawPath);
  if (!path.isAbsolute(normalized)) {
    return { ok: false, error: pathRejected("not-absolute") };
  }
  return { ok: true, path: normalized };
}

/** Structured error per part 12 (Error Model). Never includes the path. */
function pathRejected(reason: "empty" | "null-byte" | "not-absolute"): IpcError {
  return {
    code: "DIALOG_PATH_REJECTED",
    message: "The selected path failed validation.",
    details: { reason },
    recoverable: true,
  };
}

/**
 * Run one dialog operation: show, sanitize every returned path, and log
 * channel, outcome, and duration (part 12, Logging). Never rejects —
 * every failure maps to a structured {@link IpcError}.
 */
async function runDialog(
  channel: IpcChannel,
  show: () => Promise<RawDialogOutcome>,
): Promise<IpcResult<DialogFilesResult>> {
  const startedAt = Date.now();
  let outcome: RawDialogOutcome;
  try {
    outcome = await show();
  } catch (cause) {
    const reason = cause instanceof Error ? cause.message : String(cause);
    logger.error(`${channel} failed after ${elapsed(startedAt)}: ${reason}`);
    return {
      ok: false,
      error: {
        code: "DIALOG_FAILED",
        message: "The native dialog could not be shown.",
        recoverable: true,
      },
    };
  }

  if (outcome.cancelled) {
    logger.info(`${channel} cancelled (${elapsed(startedAt)})`);
    return { ok: true, data: { cancelled: true } };
  }

  const paths: string[] = [];
  for (const rawPath of outcome.rawPaths) {
    const sanitized = sanitizeDialogPath(rawPath);
    if (!sanitized.ok) {
      // Rejection reason only — never the offending path (part 15).
      logger.warn(
        `${channel} rejected a selected path (${elapsed(startedAt)})`,
        sanitized.error.details,
      );
      return { ok: false, error: sanitized.error };
    }
    paths.push(sanitized.path);
  }

  logger.info(
    `${channel} selected ${String(paths.length)} path(s) (${elapsed(startedAt)})`,
  );
  return { ok: true, data: { cancelled: false, paths } };
}

function elapsed(startedAt: number): string {
  return `${String(Date.now() - startedAt)}ms`;
}

/** Narrow a multi-path result to the single-path dialog contract. */
function toSingle(result: IpcResult<DialogFilesResult>): IpcResult<DialogFileResult> {
  if (!result.ok) {
    return result;
  }
  if (result.data.cancelled) {
    return { ok: true, data: { cancelled: true } };
  }
  const first = result.data.paths[0];
  if (first === undefined) {
    // Defensive: an empty confirmed selection behaves like a cancel.
    return { ok: true, data: { cancelled: true } };
  }
  return { ok: true, data: { cancelled: false, path: first } };
}

/**
 * Electron's dialog API only accepts a parent as a leading argument, not
 * `undefined`, so the two overloads are bridged here. Dialogs are
 * parented to the focused window when one exists (modal on Linux/Windows,
 * sheet on macOS) and fall back to app-level dialogs otherwise.
 */
function showOpen(
  parent: BrowserWindow | null,
  options: OpenDialogOptions,
): Promise<Electron.OpenDialogReturnValue> {
  return parent === null
    ? dialog.showOpenDialog(options)
    : dialog.showOpenDialog(parent, options);
}

function showSave(
  parent: BrowserWindow | null,
  options: SaveDialogOptions,
): Promise<Electron.SaveDialogReturnValue> {
  return parent === null
    ? dialog.showSaveDialog(options)
    : dialog.showSaveDialog(parent, options);
}

/** Map an open-dialog return value onto the shared raw outcome. */
function fromOpenResult(result: Electron.OpenDialogReturnValue): RawDialogOutcome {
  if (result.canceled || result.filePaths.length === 0) {
    return { cancelled: true };
  }
  return { cancelled: false, rawPaths: result.filePaths };
}

/** Open Project (part 12, File Dialogs): pick one project file. */
export function showOpenProjectDialog(
  parent: BrowserWindow | null,
): Promise<IpcResult<DialogFileResult>> {
  return runDialog(IPC_CHANNELS.dialogOpenProject, async () =>
    fromOpenResult(
      await showOpen(parent, {
        title: "Open Project",
        filters: [...PROJECT_FILTERS],
        properties: ["openFile"],
      }),
    ),
  ).then(toSingle);
}

/** Save Project (part 12, File Dialogs): pick a destination file path. */
export function showSaveProjectDialog(
  parent: BrowserWindow | null,
): Promise<IpcResult<DialogFileResult>> {
  return runDialog(IPC_CHANNELS.dialogSaveProject, async () => {
    const result = await showSave(parent, {
      title: "Save Project",
      filters: [...PROJECT_FILTERS],
      properties: ["createDirectory", "showOverwriteConfirmation"],
    });
    if (result.canceled || result.filePath.length === 0) {
      return { cancelled: true };
    }
    return { cancelled: false, rawPaths: [result.filePath] };
  }).then(toSingle);
}

/** Import Videos (part 12, File Dialogs): multi-select video files. */
export function showImportVideosDialog(
  parent: BrowserWindow | null,
): Promise<IpcResult<DialogFilesResult>> {
  return runDialog(IPC_CHANNELS.dialogImportVideos, async () =>
    fromOpenResult(
      await showOpen(parent, {
        title: "Import Videos",
        filters: [...VIDEO_FILTERS],
        properties: ["openFile", "multiSelections"],
      }),
    ),
  );
}

/** Export Folder (part 12, File Dialogs): pick an export directory. */
export function showExportFolderDialog(
  parent: BrowserWindow | null,
): Promise<IpcResult<DialogFileResult>> {
  return runDialog(IPC_CHANNELS.dialogSelectExportFolder, async () =>
    fromOpenResult(
      await showOpen(parent, {
        title: "Select Export Folder",
        properties: ["openDirectory", "createDirectory"],
      }),
    ),
  ).then(toSingle);
}

/**
 * Import folder picker (Phase 7 WP-3): pick an existing directory whose
 * videos `video:import-folder` will collect and import. No
 * `createDirectory` — importing only makes sense from a folder that
 * already has content.
 */
export function showImportFolderDialog(
  parent: BrowserWindow | null,
): Promise<IpcResult<DialogFileResult>> {
  return runDialog(IPC_CHANNELS.dialogSelectImportFolder, async () =>
    fromOpenResult(
      await showOpen(parent, {
        title: "Select Folder to Import",
        properties: ["openDirectory"],
      }),
    ),
  ).then(toSingle);
}
