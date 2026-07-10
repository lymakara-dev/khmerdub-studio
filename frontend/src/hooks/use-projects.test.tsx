/**
 * Project state hook tests (ADR-0006: jsdom + React Testing Library).
 * The service layer is mocked; the tests verify the part 06 state split:
 * the project list is TanStack Query server state keyed on
 * PROJECTS_QUERY_KEY, mutations invalidate it, and the active project id
 * is Zustand client state driven by the open/delete workflows.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
  PROJECTS_QUERY_KEY,
  projectThumbnailQueryKey,
  useCreateProject,
  useDeleteProject,
  useOpenProject,
  useProjects,
  useProjectThumbnail,
  useRenameProject,
} from "@/hooks/use-projects";
import { ApiError } from "@/services/api-error";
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
import type { Project } from "@/types/project";

vi.mock("@/services/project-service", () => ({
  deleteProjectRecord: vi.fn(),
  getProjectThumbnail: vi.fn(),
  listProjectRecords: vi.fn(),
}));

vi.mock("@/services/project-shell-service", () => ({
  closeProject: vi.fn(),
  createProject: vi.fn(),
  openProject: vi.fn(),
  saveProject: vi.fn(),
}));

const listProjectRecordsMock = vi.mocked(listProjectRecords);
const deleteProjectRecordMock = vi.mocked(deleteProjectRecord);
const getProjectThumbnailMock = vi.mocked(getProjectThumbnail);
const createProjectMock = vi.mocked(createProject);
const openProjectMock = vi.mocked(openProject);
const saveProjectMock = vi.mocked(saveProject);
const closeProjectMock = vi.mocked(closeProject);

const project: Project = {
  id: "proj-1",
  name: "Demo",
  rootPath: "/media/demo",
  description: null,
  thumbnailPath: null,
  lastOpenedAt: null,
  createdAt: "2026-07-05T09:00:00Z",
  updatedAt: "2026-07-05T09:00:00Z",
};

function createWrapper(): {
  wrapper: ({ children }: { readonly children: ReactNode }) => ReactNode;
  queryClient: QueryClient;
} {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  }
  return { wrapper: Wrapper, queryClient };
}

beforeEach(() => {
  vi.clearAllMocks();
  useAppStore.setState({ activeProjectId: null });
});

describe("useProjects", () => {
  it("exposes the recent-first list fetched through the service layer", async () => {
    listProjectRecordsMock.mockResolvedValue([project]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProjects(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([project]);
    expect(listProjectRecordsMock).toHaveBeenCalledExactlyOnceWith(
      expect.any(AbortSignal),
    );
  });

  it("surfaces structured ApiError failures", async () => {
    listProjectRecordsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProjects(), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe(
      "BACKEND_UNREACHABLE",
    );
  });
});

describe("useProjectThumbnail", () => {
  it("scopes the query key to its own family, keyed by project id", () => {
    expect(projectThumbnailQueryKey("proj-1")).toEqual([
      ...PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
      "proj-1",
    ]);
  });

  it("exposes the thumbnail content fetched through the service layer", async () => {
    getProjectThumbnailMock.mockResolvedValue({
      contentBase64: "ZmFrZS1qcGVn",
      mimeType: "image/jpeg",
    });
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProjectThumbnail(project.id), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual({
      contentBase64: "ZmFrZS1qcGVn",
      mimeType: "image/jpeg",
    });
    expect(getProjectThumbnailMock).toHaveBeenCalledExactlyOnceWith(
      project.id,
      expect.any(AbortSignal),
    );
  });

  it("treats null content as a success state, not an error (ADR-0017)", async () => {
    getProjectThumbnailMock.mockResolvedValue({
      contentBase64: null,
      mimeType: null,
    });
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProjectThumbnail(project.id), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.isError).toBe(false);
    expect(result.current.data).toEqual({ contentBase64: null, mimeType: null });
  });

  it("surfaces structured ApiError failures", async () => {
    getProjectThumbnailMock.mockRejectedValue(
      new ApiError({
        code: "PROJECT_NOT_FOUND",
        message: "The requested project does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProjectThumbnail(project.id), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("PROJECT_NOT_FOUND");
  });
});

describe("useCreateProject", () => {
  it("creates through the shell service and invalidates the list", async () => {
    createProjectMock.mockResolvedValue(project);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useCreateProject(), { wrapper });
    result.current.mutate({ name: "Demo", rootPath: "/media/demo" });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(createProjectMock).toHaveBeenCalledExactlyOnceWith({
      name: "Demo",
      rootPath: "/media/demo",
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECTS_QUERY_KEY,
    });
  });
});

describe("useOpenProject", () => {
  it("marks recency, records the active project id, and invalidates the list", async () => {
    openProjectMock.mockResolvedValue({ ...project, lastOpenedAt: "now" });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useOpenProject(), { wrapper });
    result.current.mutate(project.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(openProjectMock).toHaveBeenCalledExactlyOnceWith(project.id);
    expect(useAppStore.getState().activeProjectId).toBe(project.id);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECTS_QUERY_KEY,
    });
  });

  it("leaves the active project untouched when opening fails", async () => {
    openProjectMock.mockRejectedValue(
      new ApiError({
        code: "PROJECT_NOT_FOUND",
        message: "The requested project does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useOpenProject(), { wrapper });
    result.current.mutate("missing");

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect(useAppStore.getState().activeProjectId).toBeNull();
  });
});

describe("useRenameProject", () => {
  it("renames through project:save and invalidates the list", async () => {
    saveProjectMock.mockResolvedValue({ ...project, name: "Renamed" });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useRenameProject(), { wrapper });
    result.current.mutate({ projectId: project.id, name: "Renamed" });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(saveProjectMock).toHaveBeenCalledExactlyOnceWith(project.id, {
      name: "Renamed",
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECTS_QUERY_KEY,
    });
  });
});

describe("useDeleteProject", () => {
  it("deletes an inactive project without closing anything", async () => {
    deleteProjectRecordMock.mockResolvedValue(null);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useDeleteProject(), { wrapper });
    result.current.mutate(project.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(deleteProjectRecordMock).toHaveBeenCalledExactlyOnceWith(
      project.id,
    );
    expect(closeProjectMock).not.toHaveBeenCalled();
  });

  it("closes the active project before deleting it", async () => {
    deleteProjectRecordMock.mockResolvedValue(null);
    closeProjectMock.mockResolvedValue(null);
    useAppStore.setState({ activeProjectId: project.id });
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useDeleteProject(), { wrapper });
    result.current.mutate(project.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(closeProjectMock).toHaveBeenCalledOnce();
    expect(useAppStore.getState().activeProjectId).toBeNull();
    expect(deleteProjectRecordMock).toHaveBeenCalledExactlyOnceWith(
      project.id,
    );
  });
});
