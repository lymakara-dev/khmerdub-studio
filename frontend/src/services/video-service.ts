import { z } from "zod";

import { apiDelete, apiGet, apiPost, unwrapBackendEnvelope } from "@/services/api-client";
import { ApiError } from "@/services/api-error";
import { getIpcApi, unwrapIpcResult } from "@/services/ipc-client";
import {
  videoExportResponseSchema,
  type VideoExportRequest,
  type VideoExportResponse,
} from "@/types/export";
import {
  videoAssetListSchema,
  videoImportResponseSchema,
  videoListSchema,
  videoSchema,
  type Video,
  type VideoAsset,
  type VideoImportResponse,
} from "@/types/video";

/**
 * Service functions for the video import/library data plane (`/api/v1/videos`,
 * handbook part 20; ADR-0009). Mirrors `queue-service.ts`: every REST-backed
 * function goes through the transport-agnostic `apiGet`/`apiPost`/`apiDelete`
 * helpers, which route over IPC inside Electron (see the `ipc-client.ts`
 * route table) and fall back to direct HTTP in a plain browser or test.
 *
 * `importVideoFolder` is the one exception. Unlike the other four
 * functions it has no backend REST endpoint of its own — the recursive
 * directory walk (part 09's supported extensions) happens in the
 * Electron main process, which then submits the discovered paths as one
 * `POST /videos/import` batch (Phase 7 WP-3). That makes it a shell
 * command, not a data-plane proxy, so it follows the direct
 * `getIpcApi()` + `unwrapBackendEnvelope` pattern used by
 * `project-shell-service.ts` instead of going through `ipc-client.ts`'s
 * path-routed `IPC_ROUTES` table. It has no plain-browser fallback: the
 * filesystem walk has no browser equivalent.
 */

/** DELETE returns `data: null` per part 20. */
const nullDataSchema = z.null();

/** List a project's videos, ordered by creation time (ADR-0009). */
export function listVideoRecords(
  projectId: string,
  signal?: AbortSignal,
): Promise<Video[]> {
  return apiGet(`/videos?project_id=${projectId}`, videoListSchema, { signal });
}

/**
 * Submit a batch of absolute paths to `POST /videos/import` (ADR-0009).
 * Every path is reported individually as imported or skipped
 * (`INVALID_MEDIA`/`DUPLICATE_VIDEO`) — this never throws for a
 * per-path rejection, only for a request-level failure (e.g. an unknown
 * `project_id`).
 */
export function importVideos(
  projectId: string,
  paths: readonly string[],
  signal?: AbortSignal,
): Promise<VideoImportResponse> {
  return apiPost(
    "/videos/import",
    { project_id: projectId, paths },
    videoImportResponseSchema,
    { signal },
  );
}

/**
 * Import every supported video file under a directory via
 * `video:import-folder` (Phase 7 WP-3): the main process walks the
 * directory and submits the resulting paths as one `POST /videos/import`
 * batch, so the response shape matches {@link importVideos} exactly.
 * Electron-only; throws `IPC_CHANNEL_MISSING` outside Electron.
 */
export async function importVideoFolder(
  projectId: string,
  directory: string,
  signal?: AbortSignal,
): Promise<VideoImportResponse> {
  signal?.throwIfAborted();
  const api = getIpcApi();
  if (api === undefined) {
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: "Folder import is only available in Electron.",
      recoverable: false,
    });
  }
  const response = unwrapIpcResult(
    await api.importVideoFolder({ project_id: projectId, directory }),
  );
  return unwrapBackendEnvelope(response, videoImportResponseSchema);
}

/** Fetch a single video record. */
export function getVideoRecord(
  videoId: string,
  signal?: AbortSignal,
): Promise<Video> {
  return apiGet(`/videos/${videoId}`, videoSchema, { signal });
}

/** Delete a video record and its dependent rows. */
export function deleteVideoRecord(
  videoId: string,
  signal?: AbortSignal,
): Promise<null> {
  return apiDelete(`/videos/${videoId}`, nullDataSchema, { signal });
}

/**
 * Fetch a video's generated assets (ADR-0010: `thumbnail`/`waveform`/
 * `audio`, each carrying its raw file bytes as base64). Empty array when
 * the video has no assets yet (e.g. its `extract_audio` job stage hasn't
 * run, or it has no audio track).
 */
export function getVideoAssets(
  videoId: string,
  signal?: AbortSignal,
): Promise<VideoAsset[]> {
  return apiGet(`/videos/${videoId}/assets`, videoAssetListSchema, { signal });
}

/**
 * Export a video's chosen deliverables into a user-picked folder via
 * `POST /videos/{id}/export` (ADR-0018 user export). Every requested
 * artifact is reported individually as succeeded or failed (ADR-0009's
 * partial-success posture) — this never throws for a per-artifact
 * failure, only for a request-level one: 404 `VIDEO_NOT_FOUND`, 409
 * `EXPORT_NOT_READY` (no completed render yet), 422
 * `EXPORT_DESTINATION_INVALID` (part 15 destination validation).
 * Exported files are never tracked as Asset rows, so no cached server
 * state goes stale.
 */
export function exportVideo(
  videoId: string,
  request: VideoExportRequest,
  signal?: AbortSignal,
): Promise<VideoExportResponse> {
  return apiPost(
    `/videos/${videoId}/export`,
    {
      destination_path: request.destinationPath,
      artifacts: request.artifacts,
      subtitle_mode: request.subtitleMode,
    },
    videoExportResponseSchema,
    { signal },
  );
}
