import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useMemo } from "react";

import { PROJECT_THUMBNAILS_QUERY_KEY_PREFIX } from "@/hooks/use-projects";
import {
  deleteVideoRecord,
  exportVideo,
  getVideoAssets,
  getVideoRecord,
  importVideoFolder,
  importVideos,
  listVideoRecords,
} from "@/services/video-service";
import type { VideoExportRequest, VideoExportResponse } from "@/types/export";
import { waveformPeaksSchema, type VideoImportResponse, type WaveformPeaks } from "@/types/video";

/**
 * Video library server state (handbook part 06, "State Management": server
 * state in TanStack Query; ADR-0009). Mirrors `use-queue.ts`: the video
 * list query is the source of truth per project, and every mutation
 * invalidates the whole video-list query family on success rather than
 * scoping to one project id, matching `invalidateQueueQueries`'s broad
 * invalidation. Import/delete additionally invalidate the project
 * thumbnail family (Phase 17 WP-3; ADR-0017: those two operations are
 * the writers of `projects.thumbnail_path`).
 */

/** Base key for every video list variant, keyed by project id. */
export const VIDEOS_QUERY_KEY_PREFIX = ["videos"] as const;

/** Query key for one project's video list. */
export function videosQueryKey(projectId: string) {
  return [...VIDEOS_QUERY_KEY_PREFIX, projectId] as const;
}

/**
 * Invalidate the caches a video import/delete mutation goes stale on:
 * the whole video-list family plus the project thumbnail family, since
 * ADR-0017's `import_videos`/`delete_video` are exactly the writers of
 * `projects.thumbnail_path` (the Project Library card must pick up its
 * new thumbnail without waiting out the stale window).
 */
async function invalidateVideoMutationQueries(
  queryClient: QueryClient,
): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: VIDEOS_QUERY_KEY_PREFIX }),
    queryClient.invalidateQueries({
      queryKey: PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
    }),
  ]);
}

/**
 * Query a project's videos. Disabled when `projectId` is null (handbook
 * part 21, Loading States: no request fires until a project is active).
 */
export function useVideos(projectId: string | null) {
  return useQuery({
    queryKey: videosQueryKey(projectId ?? "none"),
    queryFn: ({ signal }) => listVideoRecords(projectId as string, signal),
    enabled: projectId !== null,
  });
}

interface ImportVideosInput {
  readonly projectId: string;
  readonly paths: readonly string[];
}

interface ImportVideoFolderInput {
  readonly projectId: string;
  readonly directory: string;
}

/** Submit a batch of absolute paths to `POST /videos/import` (ADR-0009). */
export function useImportVideos() {
  const queryClient = useQueryClient();
  return useMutation<VideoImportResponse, Error, ImportVideosInput>({
    mutationFn: ({ projectId, paths }) => importVideos(projectId, paths),
    onSuccess: async () => {
      await invalidateVideoMutationQueries(queryClient);
    },
  });
}

/** Import every supported video file under a directory (`video:import-folder`). */
export function useImportVideoFolder() {
  const queryClient = useQueryClient();
  return useMutation<VideoImportResponse, Error, ImportVideoFolderInput>({
    mutationFn: ({ projectId, directory }) =>
      importVideoFolder(projectId, directory),
    onSuccess: async () => {
      await invalidateVideoMutationQueries(queryClient);
    },
  });
}

/** Delete a video record and its dependent rows. */
export function useDeleteVideo() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (videoId: string) => deleteVideoRecord(videoId),
    onSuccess: async () => {
      await invalidateVideoMutationQueries(queryClient);
    },
  });
}

interface ExportVideoInput {
  readonly videoId: string;
  readonly request: VideoExportRequest;
}

/**
 * Export a video's chosen deliverables into a user-picked folder
 * (`POST /videos/{id}/export`; ADR-0018). A mutation — exporting writes
 * files — but deliberately with no cache invalidation: exported files
 * leave the app's management (they are never tracked as Asset rows per
 * ADR-0018), so no cached query goes stale.
 */
export function useExportVideo() {
  return useMutation<VideoExportResponse, Error, ExportVideoInput>({
    mutationFn: ({ videoId, request }) => exportVideo(videoId, request),
  });
}

/** Query key for one video's generated assets. */
export function videoAssetsQueryKey(videoId: string) {
  return [...VIDEOS_QUERY_KEY_PREFIX, videoId, "assets"] as const;
}

/**
 * Query a single video's generated assets (ADR-0010). Every video row
 * fetches its own assets independently — the ADR explicitly accepts this
 * per-video request-count cost over inlining thumbnail bytes into the
 * video list response.
 */
export function useVideoAssets(videoId: string) {
  return useQuery({
    queryKey: videoAssetsQueryKey(videoId),
    queryFn: ({ signal }) => getVideoAssets(videoId, signal),
    enabled: Boolean(videoId),
  });
}

/**
 * Derive a video's decoded waveform peaks from its already-fetched
 * asset list (ADR-0010). No separate network request — this composes
 * `useVideoAssets`'s query result rather than issuing a second fetch,
 * since a video's assets are already a single small list. `data` is
 * `undefined` until the `extract_audio` stage has produced a waveform
 * asset (a silent video never will — ADR-0010: "a video with no audio
 * track... skips extraction/waveform entirely").
 */
export function useVideoWaveform(videoId: string) {
  const assetsQuery = useVideoAssets(videoId);
  const waveformAsset = assetsQuery.data?.find(
    (asset) => asset.assetType === "waveform",
  );
  // Memoized on the base64 payload itself (not the asset object or query
  // data reference) so decode/parse only reruns when the bytes actually
  // change, rather than on every render the query result is touched.
  const waveformContentBase64 = waveformAsset?.contentBase64;
  const data: WaveformPeaks | undefined = useMemo(
    () =>
      waveformContentBase64 === undefined
        ? undefined
        : waveformPeaksSchema.parse(JSON.parse(atob(waveformContentBase64)) as unknown),
    [waveformContentBase64],
  );
  return { ...assetsQuery, data };
}

/** Query key for a single video record. */
export function videoQueryKey(videoId: string) {
  return [...VIDEOS_QUERY_KEY_PREFIX, videoId, "detail"] as const;
}

/** Query a single video by id, for pages that need one video's metadata directly. */
export function useVideo(videoId: string) {
  return useQuery({
    queryKey: videoQueryKey(videoId),
    queryFn: ({ signal }) => getVideoRecord(videoId, signal),
    enabled: Boolean(videoId),
  });
}
