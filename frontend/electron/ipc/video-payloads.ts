/**
 * Payload validation for the video IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types, file paths, UUIDs; part 15, File System Security).
 *
 * Pure functions with no Electron dependency, mirroring the validation
 * style of `./project-payloads.ts` and `./queue-payloads.ts`. Every
 * rejection carries a machine-readable kebab-case reason; reasons never
 * include the offending values — file paths are user data (part 15).
 *
 * Validated payloads are reconstructed field by field (never forwarded
 * verbatim), so exactly the checked fields reach the backend. Paths are
 * normalized here the same way `../dialogs` sanitizes dialog results:
 * empty strings, null bytes, and paths that are not absolute after
 * normalization are rejected. This applies identically to every path
 * source — native dialog, folder walk, and drag-and-drop resolution —
 * because a renderer-supplied string is never trusted as a file path
 * without main-process validation. The backend revalidates server-side
 * per ADR-0009 (existence, regular file, symlink escape).
 */

import * as path from "node:path";

import type {
  ExportArtifact,
  SubtitleMode,
  VideoExportPayload,
  VideoFolderImportPayload,
  VideoImportPayload,
} from "./contract";

/** Outcome of one payload check: the typed value or a rejection reason. */
export type PayloadCheck<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: string };

/** Backend video/project ids are UUIDs (part 20, Validation: UUIDs). */
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function rejected<T>(reason: string): PayloadCheck<T> {
  return { ok: false, reason };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isUuid(value: unknown): value is string {
  return typeof value === "string" && UUID_PATTERN.test(value);
}

/**
 * Normalize one absolute path, or return null when it is invalid: empty,
 * contains a null byte, or is not absolute after normalization (the same
 * checks as `sanitizeDialogPath` in `../dialogs`).
 */
function normalizeAbsolutePath(candidate: unknown): string | null {
  if (typeof candidate !== "string" || candidate.length === 0) {
    return null;
  }
  if (candidate.includes("\0")) {
    return null;
  }
  const normalized = path.normalize(candidate);
  if (!path.isAbsolute(normalized)) {
    return null;
  }
  return normalized;
}

/**
 * Validate a single video-id argument (`[videoId]`) for `video:get` and
 * `video:delete`.
 */
export function checkVideoIdArgs(args: readonly unknown[]): PayloadCheck<string> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isUuid(candidate)) {
    return rejected("id-not-uuid");
  }
  return { ok: true, value: candidate };
}

/**
 * Validate the single required project-id argument for `video:list`
 * (`GET /videos?project_id=` — the query parameter is required per
 * ADR-0009).
 */
export function checkListVideosArgs(args: readonly unknown[]): PayloadCheck<string> {
  return checkVideoIdArgs(args);
}

/**
 * Validate the `video:import` batch payload
 * (`[{ project_id, paths }]`). Mirrors the backend request model:
 * UUID project id, non-empty list of absolute paths (backend requires
 * `min_length=1`), unknown fields rejected (the API uses
 * `extra="forbid"`). Paths are normalized in the reconstruction.
 */
export function checkVideoImportArgs(
  args: readonly unknown[],
): PayloadCheck<VideoImportPayload> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  for (const key of Object.keys(candidate)) {
    if (key !== "project_id" && key !== "paths") {
      return rejected("unexpected-field");
    }
  }

  const projectId = candidate["project_id"];
  if (!isUuid(projectId)) {
    return rejected("project-id-not-uuid");
  }
  const rawPaths = candidate["paths"];
  if (!Array.isArray(rawPaths)) {
    return rejected("paths-not-array");
  }
  if (rawPaths.length === 0) {
    return rejected("paths-empty");
  }
  const paths: string[] = [];
  for (const rawPath of rawPaths) {
    const normalized = normalizeAbsolutePath(rawPath);
    if (normalized === null) {
      return rejected("path-invalid");
    }
    paths.push(normalized);
  }
  return { ok: true, value: { project_id: projectId, paths } };
}

/** The seven ADR-0018 export artifact names accepted by the backend. */
const EXPORT_ARTIFACTS: ReadonlySet<string> = new Set<ExportArtifact>([
  "mp4",
  "mov",
  "mkv",
  "wav",
  "mp3",
  "srt",
  "vtt",
]);

/** The three ADR-0018 subtitle content modes. */
const SUBTITLE_MODES: ReadonlySet<string> = new Set<SubtitleMode>([
  "original",
  "khmer",
  "bilingual",
]);

function isExportArtifact(value: unknown): value is ExportArtifact {
  return typeof value === "string" && EXPORT_ARTIFACTS.has(value);
}

function isSubtitleMode(value: unknown): value is SubtitleMode {
  return typeof value === "string" && SUBTITLE_MODES.has(value);
}

/** Validated `backend:export-video` arguments. */
export interface ExportVideoArgs {
  readonly videoId: string;
  readonly payload: VideoExportPayload;
}

/**
 * Validate `[videoId, payload]` for `backend:export-video` (Phase 18
 * WP-3; ADR-0018). Mirrors the backend request model and the
 * `checkVideoImportArgs` posture: UUID video id; a non-empty artifact
 * list drawn from the seven ADR-0018 names (backend requires
 * `min_length=1`); an optional subtitle mode from the three ADR-0018
 * modes; an absolute destination directory (normalized like every
 * other renderer-supplied path); unknown fields rejected (the API uses
 * `extra="forbid"`). The payload is reconstructed field by field. The
 * backend revalidates the destination server-side per part 15
 * (exists, writable, no symlink escape).
 */
export function checkExportVideoArgs(
  args: readonly unknown[],
): PayloadCheck<ExportVideoArgs> {
  if (args.length !== 2) {
    return rejected("argument-count");
  }
  const videoId = args[0];
  if (!isUuid(videoId)) {
    return rejected("id-not-uuid");
  }
  const candidate = args[1];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  for (const key of Object.keys(candidate)) {
    if (
      key !== "destination_path" &&
      key !== "artifacts" &&
      key !== "subtitle_mode"
    ) {
      return rejected("unexpected-field");
    }
  }

  const destinationPath = normalizeAbsolutePath(candidate["destination_path"]);
  if (destinationPath === null) {
    return rejected("destination-path-invalid");
  }
  const rawArtifacts = candidate["artifacts"];
  if (!Array.isArray(rawArtifacts)) {
    return rejected("artifacts-not-array");
  }
  if (rawArtifacts.length === 0) {
    return rejected("artifacts-empty");
  }
  const artifacts: ExportArtifact[] = [];
  for (const rawArtifact of rawArtifacts) {
    if (!isExportArtifact(rawArtifact)) {
      return rejected("artifact-unknown");
    }
    artifacts.push(rawArtifact);
  }
  const payload: {
    destination_path: string;
    artifacts: ExportArtifact[];
    subtitle_mode?: SubtitleMode;
  } = { destination_path: destinationPath, artifacts };
  if ("subtitle_mode" in candidate) {
    const rawMode = candidate["subtitle_mode"];
    if (!isSubtitleMode(rawMode)) {
      return rejected("subtitle-mode-unknown");
    }
    payload.subtitle_mode = rawMode;
  }
  return { ok: true, value: { videoId, payload } };
}

/**
 * Validate the `video:import-folder` payload
 * (`[{ project_id, directory }]`): UUID project id and one absolute
 * directory path (normalized), unknown fields rejected.
 */
export function checkVideoFolderImportArgs(
  args: readonly unknown[],
): PayloadCheck<VideoFolderImportPayload> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  for (const key of Object.keys(candidate)) {
    if (key !== "project_id" && key !== "directory") {
      return rejected("unexpected-field");
    }
  }

  const projectId = candidate["project_id"];
  if (!isUuid(projectId)) {
    return rejected("project-id-not-uuid");
  }
  const directory = normalizeAbsolutePath(candidate["directory"]);
  if (directory === null) {
    return rejected("directory-invalid");
  }
  return { ok: true, value: { project_id: projectId, directory } };
}
