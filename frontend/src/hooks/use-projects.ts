import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteProjectRecord,
  getProjectThumbnail,
  listProjectRecords,
} from "@/services/project-service";
import {
  closeProject,
  createProject,
  openProject,
  saveProject,
} from "@/services/project-shell-service";
import { useAppStore } from "@/store/app-store";
import type { ProjectCreateInput } from "@/types/project";

/**
 * Project server state (handbook part 06, "State Management": server
 * state in TanStack Query). The list query is the single source for the
 * library and, because the backend orders it most-recently-opened first
 * (ADR-0007), also the recent projects list. Mutations run through the
 * service layer and invalidate the list; the renderer's active project
 * id is client state in the Zustand store.
 */

export const PROJECTS_QUERY_KEY = ["projects"] as const;

/** Query the recent-first project list through the service layer. */
export function useProjects() {
  return useQuery({
    queryKey: PROJECTS_QUERY_KEY,
    queryFn: ({ signal }) => listProjectRecords(signal),
  });
}

/**
 * Base key for every project thumbnail query (Phase 17 WP-3; ADR-0017).
 * A distinct family rather than a `PROJECTS_QUERY_KEY` child: thumbnails
 * change only when a video is imported or deleted (`import_videos`
 * assigns, `delete_video` recomputes — never the project mutations that
 * invalidate the list), so the video mutations in `use-videos.ts`
 * invalidate this family and the frequent list invalidations skip it.
 */
export const PROJECT_THUMBNAILS_QUERY_KEY_PREFIX = [
  "project-thumbnails",
] as const;

/** Query key for one project's thumbnail content. */
export function projectThumbnailQueryKey(projectId: string) {
  return [...PROJECT_THUMBNAILS_QUERY_KEY_PREFIX, projectId] as const;
}

/**
 * Query a project's thumbnail content (ADR-0017 via ADR-0010's base64
 * convention). Every library card fetches its own thumbnail
 * independently, the same per-item posture as `useVideoAssets`. Null
 * `contentBase64`/`mimeType` is a valid success state (most projects
 * start without a thumbnail), never an error — callers fall back to the
 * placeholder for it.
 */
export function useProjectThumbnail(projectId: string) {
  return useQuery({
    queryKey: projectThumbnailQueryKey(projectId),
    queryFn: ({ signal }) => getProjectThumbnail(projectId, signal),
    enabled: Boolean(projectId),
  });
}

/** Create a project via the `project:create` shell command. */
export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ProjectCreateInput) => createProject(input),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  });
}

/**
 * Open a project via `project:open`: the backend stamps recency, the
 * Electron shell updates the window title, and the renderer records the
 * active project id. The list is invalidated because its order changed.
 */
export function useOpenProject() {
  const queryClient = useQueryClient();
  const setActiveProjectId = useAppStore((state) => state.setActiveProjectId);
  return useMutation({
    mutationFn: (projectId: string) => openProject(projectId),
    onSuccess: async (project) => {
      setActiveProjectId(project.id);
      await queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  });
}

/**
 * Rename a project via `project:save` (ADR-0007: an explicit PATCH flush;
 * the shell refreshes the window title when the active project is
 * renamed).
 */
export function useRenameProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, name }: { projectId: string; name: string }) =>
      saveProject(projectId, { name }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  });
}

/**
 * Delete a project record. Deleting the currently open project closes it
 * first (`project:close` clears the shell's active project and window
 * title) so no state points at a missing record.
 */
export function useDeleteProject() {
  const queryClient = useQueryClient();
  const activeProjectId = useAppStore((state) => state.activeProjectId);
  const setActiveProjectId = useAppStore((state) => state.setActiveProjectId);
  return useMutation({
    mutationFn: async (projectId: string) => {
      if (projectId === activeProjectId) {
        await closeProject();
        setActiveProjectId(null);
      }
      await deleteProjectRecord(projectId);
      return projectId;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: PROJECTS_QUERY_KEY });
    },
  });
}
