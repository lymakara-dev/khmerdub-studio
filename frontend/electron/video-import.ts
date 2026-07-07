/**
 * Folder walk for video import (Phase 7 WP-3; part 09, Supported Input
 * Formats; part 15, File System Security).
 *
 * Given a validated directory, recursively collects the files whose
 * extension is one of part 09's supported video formats so the handler
 * can submit them as one `POST /videos/import` batch (ADR-0009) — the
 * same submission path as the native Import Videos dialog and
 * drag-and-drop.
 *
 * Safety rules:
 * - Symlinks (file or directory) are skipped entirely: directory
 *   symlinks can cycle or escape the selected folder (part 15: reject
 *   symlink traversal), and the backend revalidates every path anyway.
 * - An unreadable subdirectory is skipped and counted, not fatal —
 *   one bad directory must not block the rest of a folder import
 *   (ADR-0009's partial-success philosophy). Only an unreadable root
 *   fails the walk.
 * - Full user paths are never logged (part 15); only counts and error
 *   codes are recorded.
 */

import * as fs from "node:fs/promises";
import * as path from "node:path";

import type { IpcError } from "./ipc/contract";
import { createLogger } from "./logger";

const logger = createLogger("video-import");

/**
 * Part 09 supported video input formats (lowercase, without the dot).
 * Matches the Import Videos dialog filter in `./dialogs`.
 */
export const SUPPORTED_VIDEO_EXTENSIONS: readonly string[] = [
  "mp4",
  "mov",
  "mkv",
  "avi",
  "webm",
];

/** Successful walk: sorted files plus skipped-directory diagnostics. */
export interface FolderWalk {
  /** Absolute paths of supported video files, sorted for a stable batch. */
  readonly files: readonly string[];
  /** Subdirectories skipped because they could not be read. */
  readonly unreadableDirectoryCount: number;
}

/** Outcome of one folder walk. Never rejects. */
export type FolderWalkOutcome =
  | { readonly ok: true; readonly value: FolderWalk }
  | { readonly ok: false; readonly error: IpcError };

/** True when the filename carries a part 09 video extension. */
function hasSupportedExtension(filename: string): boolean {
  const extension = path.extname(filename).toLowerCase();
  if (extension.length === 0) {
    return false;
  }
  return SUPPORTED_VIDEO_EXTENSIONS.includes(extension.slice(1));
}

/** Extract the `code` of a Node.js filesystem error, if present. */
function fsErrorCode(cause: unknown): string {
  if (
    typeof cause === "object" &&
    cause !== null &&
    "code" in cause &&
    typeof (cause as { code: unknown }).code === "string"
  ) {
    return (cause as { code: string }).code;
  }
  return "UNKNOWN";
}

/**
 * Recursively collect part 09's supported video files under `directory`
 * (which must already be a validated absolute path). Never rejects: an
 * unreadable root maps to a structured `FOLDER_UNREADABLE` error.
 */
export async function collectVideoFiles(directory: string): Promise<FolderWalkOutcome> {
  const startedAt = Date.now();
  const files: string[] = [];
  let unreadableDirectoryCount = 0;

  // Iterative traversal: no recursion depth limit to trip on deep trees.
  const pending: string[] = [directory];
  let isRoot = true;
  while (pending.length > 0) {
    const current = pending.pop();
    if (current === undefined) {
      break;
    }
    let entries;
    try {
      entries = await fs.readdir(current, { withFileTypes: true });
    } catch (cause) {
      const reason = fsErrorCode(cause);
      if (isRoot) {
        logger.warn(`Folder walk failed: root unreadable (${reason})`);
        return {
          ok: false,
          error: {
            code: "FOLDER_UNREADABLE",
            message: "The selected folder could not be read.",
            details: { reason },
            recoverable: true,
          },
        };
      }
      unreadableDirectoryCount += 1;
      continue;
    } finally {
      isRoot = false;
    }
    for (const entry of entries) {
      const entryPath = path.join(current, entry.name);
      // Dirent type checks do not follow symlinks: a symlinked file or
      // directory is neither isFile() nor isDirectory(), so symlinks are
      // skipped entirely (part 15).
      if (entry.isDirectory()) {
        pending.push(entryPath);
      } else if (entry.isFile() && hasSupportedExtension(entry.name)) {
        files.push(entryPath);
      }
    }
  }

  files.sort();
  logger.info(
    `Folder walk collected ${String(files.length)} video file(s), ` +
      `skipped ${String(unreadableDirectoryCount)} unreadable directorie(s) ` +
      `(${String(Date.now() - startedAt)}ms)`,
  );
  return { ok: true, value: { files, unreadableDirectoryCount } };
}
