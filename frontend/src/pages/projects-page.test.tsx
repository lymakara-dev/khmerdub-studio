/**
 * Project library page component tests (ADR-0006: jsdom + React Testing
 * Library; part 06 "Mock IPC during frontend tests"). The service layer
 * is mocked; the TanStack Query hooks and Zustand store run for real, so
 * the tests cover the full page workflows: recent-first list rendering,
 * the create flow with the native directory picker mocked, open marking
 * recency and setting the active project, rename through project:save,
 * and delete behind a confirmation dialog.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectsPage } from "@/pages/projects-page";
import { ApiError } from "@/services/api-error";
import {
  isDirectoryPickerAvailable,
  pickDirectory,
} from "@/services/dialog-service";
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

vi.mock("@/services/dialog-service", () => ({
  isDirectoryPickerAvailable: vi.fn(),
  pickDirectory: vi.fn(),
}));

const listProjectRecordsMock = vi.mocked(listProjectRecords);
const deleteProjectRecordMock = vi.mocked(deleteProjectRecord);
const getProjectThumbnailMock = vi.mocked(getProjectThumbnail);
const createProjectMock = vi.mocked(createProject);
const openProjectMock = vi.mocked(openProject);
const saveProjectMock = vi.mocked(saveProject);
const closeProjectMock = vi.mocked(closeProject);
const isDirectoryPickerAvailableMock = vi.mocked(isDirectoryPickerAvailable);
const pickDirectoryMock = vi.mocked(pickDirectory);

function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: "proj-1",
    name: "Demo",
    rootPath: "/media/demo",
    description: null,
    thumbnailPath: null,
    lastOpenedAt: null,
    createdAt: "2026-07-05T09:00:00Z",
    updatedAt: "2026-07-05T09:00:00Z",
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ProjectsPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  useAppStore.setState({ activeProjectId: null });
  isDirectoryPickerAvailableMock.mockReturnValue(false);
  // Most projects have no thumbnail yet — ADR-0017's null-content
  // success state; per-row rendering is covered in
  // project-list-item.test.tsx.
  getProjectThumbnailMock.mockResolvedValue({
    contentBase64: null,
    mimeType: null,
  });
});

afterEach(() => {
  cleanup();
});

describe("project list", () => {
  it("renders the projects in the backend's recent-first order", async () => {
    listProjectRecordsMock.mockResolvedValue([
      makeProject({
        id: "proj-recent",
        name: "Recent",
        lastOpenedAt: "2026-07-06T10:00:00Z",
      }),
      makeProject({ id: "proj-old", name: "Older" }),
    ]);

    renderPage();

    const list = await screen.findByRole("list", { name: "Projects" });
    const items = list.querySelectorAll("li");
    expect(items).toHaveLength(2);
    expect(items[0].textContent).toContain("Recent");
    expect(items[0].textContent).toContain("Last opened");
    expect(items[1].textContent).toContain("Older");
    expect(items[1].textContent).toContain("Never opened");
  });

  it("shows the empty state with a create action when no projects exist", async () => {
    listProjectRecordsMock.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText("No projects yet")).toBeDefined();
    expect(
      screen.getByRole("button", { name: /Create your first project/ }),
    ).toBeDefined();
  });

  it("shows the error state with a retry action when loading fails", async () => {
    listProjectRecordsMock
      .mockRejectedValueOnce(
        new ApiError({
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        }),
      )
      .mockResolvedValueOnce([makeProject()]);

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("could not be loaded");

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("Demo")).toBeDefined();
  });
});

describe("create flow", () => {
  it("creates a project with a directory chosen through the native picker", async () => {
    listProjectRecordsMock.mockResolvedValue([]);
    isDirectoryPickerAvailableMock.mockReturnValue(true);
    pickDirectoryMock.mockResolvedValue("/media/new-project");
    createProjectMock.mockResolvedValue(
      makeProject({ id: "proj-new", name: "New Project" }),
    );

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /New project/ }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("Create project");

    fireEvent.click(screen.getByRole("button", { name: "Browse…" }));
    await waitFor(() => {
      expect(
        (screen.getByLabelText("Root directory") as HTMLInputElement).value,
      ).toBe("/media/new-project");
    });

    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "New Project" },
    });
    fireEvent.change(screen.getByLabelText("Description (optional)"), {
      target: { value: "Fresh" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => {
      expect(createProjectMock).toHaveBeenCalledExactlyOnceWith({
        name: "New Project",
        rootPath: "/media/new-project",
        description: "Fresh",
      });
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  it("falls back to manual path entry when the picker is unavailable", async () => {
    listProjectRecordsMock.mockResolvedValue([]);
    isDirectoryPickerAvailableMock.mockReturnValue(false);
    createProjectMock.mockResolvedValue(makeProject());

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /New project/ }),
    );
    await screen.findByRole("dialog");

    expect(screen.queryByRole("button", { name: "Browse…" })).toBeNull();

    fireEvent.change(screen.getByLabelText("Name"), {
      target: { value: "Manual" },
    });
    fireEvent.change(screen.getByLabelText("Root directory"), {
      target: { value: "/media/manual" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    await waitFor(() => {
      expect(createProjectMock).toHaveBeenCalledExactlyOnceWith({
        name: "Manual",
        rootPath: "/media/manual",
      });
    });
  });

  it("validates the form inline and does not submit invalid input", async () => {
    listProjectRecordsMock.mockResolvedValue([]);

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: /New project/ }),
    );
    await screen.findByRole("dialog");

    fireEvent.change(screen.getByLabelText("Root directory"), {
      target: { value: "relative/path" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));

    expect(await screen.findByText("Project name is required.")).toBeDefined();
    expect(
      screen.getByText("Root directory must be an absolute path."),
    ).toBeDefined();
    expect(createProjectMock).not.toHaveBeenCalled();
  });
});

describe("open flow", () => {
  it("marks recency through project:open and records the active project", async () => {
    const project = makeProject();
    listProjectRecordsMock.mockResolvedValue([project]);
    openProjectMock.mockResolvedValue({
      ...project,
      lastOpenedAt: "2026-07-06T11:00:00Z",
    });

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /Open/ }));

    await waitFor(() => {
      expect(openProjectMock).toHaveBeenCalledExactlyOnceWith(project.id);
    });
    await waitFor(() => {
      expect(useAppStore.getState().activeProjectId).toBe(project.id);
    });
    // The row is marked as the active project.
    const list = screen.getByRole("list", { name: "Projects" });
    await waitFor(() => {
      expect(list.querySelector('[aria-current="true"]')).not.toBeNull();
    });
  });

  it("shows a structured error when opening fails", async () => {
    listProjectRecordsMock.mockResolvedValue([makeProject()]);
    openProjectMock.mockRejectedValue(
      new ApiError({
        code: "PROJECT_NOT_FOUND",
        message: "The requested project does not exist.",
        recoverable: true,
      }),
    );

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /Open/ }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("could not be opened");
    expect(useAppStore.getState().activeProjectId).toBeNull();
  });
});

describe("rename flow", () => {
  it("renames through project:save from the prefilled dialog", async () => {
    const project = makeProject();
    listProjectRecordsMock.mockResolvedValue([project]);
    saveProjectMock.mockResolvedValue({ ...project, name: "Renamed" });

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Rename Demo" }),
    );

    const input = (await screen.findByLabelText("Name")) as HTMLInputElement;
    expect(input.value).toBe("Demo");

    fireEvent.change(input, { target: { value: "Renamed" } });
    fireEvent.click(screen.getByRole("button", { name: "Rename" }));

    await waitFor(() => {
      expect(saveProjectMock).toHaveBeenCalledExactlyOnceWith(project.id, {
        name: "Renamed",
      });
    });
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });
});

describe("delete flow", () => {
  it("deletes only after the confirmation dialog is accepted", async () => {
    const project = makeProject();
    listProjectRecordsMock.mockResolvedValue([project]);
    deleteProjectRecordMock.mockResolvedValue(null);

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Delete Demo" }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("cannot be undone");
    expect(deleteProjectRecordMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete project" }));

    await waitFor(() => {
      expect(deleteProjectRecordMock).toHaveBeenCalledExactlyOnceWith(
        project.id,
      );
    });
    expect(closeProjectMock).not.toHaveBeenCalled();
  });

  it("does not delete when the confirmation is cancelled", async () => {
    listProjectRecordsMock.mockResolvedValue([makeProject()]);

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Delete Demo" }),
    );
    await screen.findByRole("dialog");

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(deleteProjectRecordMock).not.toHaveBeenCalled();
  });
});
