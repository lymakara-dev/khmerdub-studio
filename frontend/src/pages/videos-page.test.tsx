/**
 * Video library page component tests (ADR-0006: jsdom + React Testing
 * Library; part 06 "Mock IPC during frontend tests"). The service layer
 * is mocked; the TanStack Query hooks and Zustand store run for real, so
 * the tests cover the full page workflow: the no-active-project gate
 * (WP-4 accepted extension), list rendering with metadata, loading/error/
 * empty states, native-dialog and drag-and-drop import with per-file
 * skip feedback, and delete behind a confirmation dialog.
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

import { VideosPage } from "@/pages/videos-page";
import { ApiError } from "@/services/api-error";
import {
  isDirectoryPickerAvailable,
  pickImportFolder,
  pickImportVideos,
} from "@/services/dialog-service";
import {
  deleteVideoRecord,
  getVideoAssets,
  importVideoFolder,
  importVideos,
  listVideoRecords,
} from "@/services/video-service";
import { useAppStore } from "@/store/app-store";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  deleteVideoRecord: vi.fn(),
  getVideoAssets: vi.fn(),
  importVideoFolder: vi.fn(),
  importVideos: vi.fn(),
  listVideoRecords: vi.fn(),
}));

vi.mock("@/services/dialog-service", () => ({
  isDirectoryPickerAvailable: vi.fn(),
  pickImportFolder: vi.fn(),
  pickImportVideos: vi.fn(),
}));

const listVideoRecordsMock = vi.mocked(listVideoRecords);
const importVideosMock = vi.mocked(importVideos);
const importVideoFolderMock = vi.mocked(importVideoFolder);
const deleteVideoRecordMock = vi.mocked(deleteVideoRecord);
const getVideoAssetsMock = vi.mocked(getVideoAssets);
const isDirectoryPickerAvailableMock = vi.mocked(isDirectoryPickerAvailable);
const pickImportVideosMock = vi.mocked(pickImportVideos);
const pickImportFolderMock = vi.mocked(pickImportFolder);

function makeVideo(overrides: Partial<Video> = {}): Video {
  return {
    id: "video-1",
    projectId: "proj-1",
    filename: "clip.mp4",
    width: 1920,
    height: 1080,
    fps: 29.97,
    durationMs: 65000,
    videoCodec: "h264",
    audioCodec: "aac",
    checksum: "checksum-1",
    jobId: null,
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <VideosPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  useAppStore.setState({ activeProjectId: "proj-1" });
  isDirectoryPickerAvailableMock.mockReturnValue(false);
  getVideoAssetsMock.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("no active project", () => {
  it("renders an empty state instead of fetching videos", () => {
    useAppStore.setState({ activeProjectId: null });

    renderPage();

    expect(
      screen.getByText("Open a project to see its videos"),
    ).toBeDefined();
    expect(listVideoRecordsMock).not.toHaveBeenCalled();
  });
});

describe("video list", () => {
  it("renders videos with resolution, duration, and codec", async () => {
    listVideoRecordsMock.mockResolvedValue([
      makeVideo({
        width: 1280,
        height: 720,
        durationMs: 90_000,
        videoCodec: "hevc",
      }),
    ]);

    renderPage();

    const list = await screen.findByRole("list", { name: "Videos" });
    expect(list.textContent).toContain("clip.mp4");
    expect(list.textContent).toContain("1280×720");
    expect(list.textContent).toContain("1:30");
    expect(list.textContent).toContain("hevc");
  });

  it("shows the empty state when the project has no videos", async () => {
    listVideoRecordsMock.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText("No videos yet")).toBeDefined();
  });

  it("shows the error state with a retry action when loading fails", async () => {
    listVideoRecordsMock
      .mockRejectedValueOnce(
        new ApiError({
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        }),
      )
      .mockResolvedValueOnce([makeVideo()]);

    renderPage();

    expect(await screen.findByText(/could not be loaded/)).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("clip.mp4")).toBeDefined();
  });
});

describe("import flow", () => {
  it("imports files chosen through the native dialog and surfaces skip feedback", async () => {
    listVideoRecordsMock.mockResolvedValue([]);
    isDirectoryPickerAvailableMock.mockReturnValue(true);
    pickImportVideosMock.mockResolvedValue([
      "/videos/clip.mp4",
      "/videos/bad.mp4",
    ]);
    importVideosMock.mockResolvedValue({
      imported: [makeVideo()],
      skipped: [
        {
          path: "/videos/bad.mp4",
          code: "INVALID_MEDIA",
          message: "Corrupt file",
        },
      ],
    });

    renderPage();
    await screen.findByText("No videos yet");

    fireEvent.click(screen.getByRole("button", { name: "Import files…" }));

    await waitFor(() => {
      expect(importVideosMock).toHaveBeenCalledExactlyOnceWith("proj-1", [
        "/videos/clip.mp4",
        "/videos/bad.mp4",
      ]);
    });
    expect(await screen.findByText(/not imported/)).toBeDefined();
    expect(screen.getByText(/Corrupt file/)).toBeDefined();
  });

  it("imports a folder chosen through the native folder picker", async () => {
    listVideoRecordsMock.mockResolvedValue([]);
    isDirectoryPickerAvailableMock.mockReturnValue(true);
    pickImportFolderMock.mockResolvedValue("/videos/incoming");
    importVideoFolderMock.mockResolvedValue({
      imported: [makeVideo()],
      skipped: [],
    });

    renderPage();
    await screen.findByText("No videos yet");

    fireEvent.click(screen.getByRole("button", { name: "Import folder…" }));

    await waitFor(() => {
      expect(importVideoFolderMock).toHaveBeenCalledExactlyOnceWith(
        "proj-1",
        "/videos/incoming",
      );
    });
  });

  it("surfaces an import error", async () => {
    listVideoRecordsMock.mockResolvedValue([]);
    isDirectoryPickerAvailableMock.mockReturnValue(true);
    pickImportVideosMock.mockResolvedValue(["/videos/clip.mp4"]);
    importVideosMock.mockRejectedValue(
      new ApiError({
        code: "PROJECT_NOT_FOUND",
        message: "The requested project does not exist.",
        recoverable: true,
      }),
    );

    renderPage();
    await screen.findByText("No videos yet");

    fireEvent.click(screen.getByRole("button", { name: "Import files…" }));

    expect(
      await screen.findByText("The requested project does not exist."),
    ).toBeDefined();
  });

  it("resolves dropped files through the preload API and imports them, skipping unresolved entries", async () => {
    listVideoRecordsMock.mockResolvedValue([]);
    importVideosMock.mockResolvedValue({
      imported: [makeVideo()],
      skipped: [],
    });
    const resolveDroppedFiles = vi
      .fn()
      .mockReturnValue(["/videos/dropped.mp4", null]);
    vi.stubGlobal("khmerdub", { resolveDroppedFiles });

    renderPage();
    await screen.findByText("No videos yet");

    const dropZone = screen.getByRole("group", { name: "Import videos" });
    const file = new File(["content"], "dropped.mp4", { type: "video/mp4" });
    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    await waitFor(() => {
      expect(importVideosMock).toHaveBeenCalledExactlyOnceWith("proj-1", [
        "/videos/dropped.mp4",
      ]);
    });
    expect(resolveDroppedFiles).toHaveBeenCalledOnce();
  });
});

describe("delete flow", () => {
  it("deletes only after the confirmation dialog is accepted", async () => {
    listVideoRecordsMock.mockResolvedValue([makeVideo()]);
    deleteVideoRecordMock.mockResolvedValue(null);

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Delete clip.mp4" }),
    );

    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("cannot be undone");
    expect(deleteVideoRecordMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete video" }));

    await waitFor(() => {
      expect(deleteVideoRecordMock).toHaveBeenCalledExactlyOnceWith(
        "video-1",
      );
    });
  });

  it("does not delete when the confirmation is cancelled", async () => {
    listVideoRecordsMock.mockResolvedValue([makeVideo()]);

    renderPage();
    fireEvent.click(
      await screen.findByRole("button", { name: "Delete clip.mp4" }),
    );
    await screen.findByRole("dialog");

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(deleteVideoRecordMock).not.toHaveBeenCalled();
  });
});
