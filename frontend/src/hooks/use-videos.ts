import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteVideoRecord,
  importVideoFolder,
  importVideos,
  listVideoRecords,
} from "@/services/video-service";
import type { VideoImportResponse } from "@/types/video";

/**
 * Video library server state (handbook part 06, "State Management": server
 * state in TanStack Query; ADR-0009). Mirrors `use-queue.ts`: the video
 * list query is the source of truth per project, and every mutation
 * invalidates the whole video-list query family on success rather than
 * scoping to one project id, matching `invalidateQueueQueries`'s broad
 * invalidation.
 */

/** Base key for every video list variant, keyed by project id. */
export const VIDEOS_QUERY_KEY_PREFIX = ["videos"] as const;

/** Query key for one project's video list. */
export function videosQueryKey(projectId: string) {
  return [...VIDEOS_QUERY_KEY_PREFIX, projectId] as const;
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
      await queryClient.invalidateQueries({ queryKey: VIDEOS_QUERY_KEY_PREFIX });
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
      await queryClient.invalidateQueries({ queryKey: VIDEOS_QUERY_KEY_PREFIX });
    },
  });
}

/** Delete a video record and its dependent rows. */
export function useDeleteVideo() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (videoId: string) => deleteVideoRecord(videoId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: VIDEOS_QUERY_KEY_PREFIX });
    },
  });
}
