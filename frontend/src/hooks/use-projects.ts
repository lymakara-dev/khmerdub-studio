import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteProjectRecord,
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
