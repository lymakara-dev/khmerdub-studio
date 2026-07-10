/**
 * Export page component tests (ADR-0006: jsdom + React Testing Library;
 * part 06 "Mock IPC during frontend tests"; Phase 18 WP-3; ADR-0018).
 * The service layer is mocked; the TanStack Query hooks and Zustand
 * store run for real, so the tests cover the full page workflow: the
 * no-active-project gate, the render-complete readiness posture
 * (not-ready videos stay visible but disabled with a hint), artifact
 * selection, the subtitle-mode picker's srt/vtt-only enablement, the
 * destination folder pick flow, the export mutation's request shape,
 * per-artifact result display including a failure reason, and
 * request-level error display (409 EXPORT_NOT_READY).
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

import { ExportPage } from "@/pages/export-page";
import { ApiError } from "@/services/api-error";
import { pickDirectory } from "@/services/dialog-service";
import { getJobRenderJobs } from "@/services/queue-service";
import { exportVideo, listVideoRecords } from "@/services/video-service";
import { useAppStore } from "@/store/app-store";
import type { VideoExportResponse } from "@/types/export";
import type { RenderJob } from "@/types/queue";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  exportVideo: vi.fn(),
  listVideoRecords: vi.fn(),
}));

vi.mock("@/services/queue-service", () => ({
  getJobRenderJobs: vi.fn(),
}));

vi.mock("@/services/dialog-service", () => ({
  pickDirectory: vi.fn(),
}));

const listVideoRecordsMock = vi.mocked(listVideoRecords);
const exportVideoMock = vi.mocked(exportVideo);
const getJobRenderJobsMock = vi.mocked(getJobRenderJobs);
const pickDirectoryMock = vi.mocked(pickDirectory);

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
    jobId: "job-1",
    ...overrides,
  };
}

function makeRenderJob(overrides: Partial<RenderJob> = {}): RenderJob {
  return {
    id: "render-1",
    jobId: "job-1",
    encoder: "h264_nvenc",
    preset: "p5",
    outputPath: "/media/video-1/rendering/clip.mp4",
    completed: true,
    renderDurationMs: 12345,
    createdAt: "2026-07-10T00:00:00Z",
    updatedAt: "2026-07-10T00:00:00Z",
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ExportPage />
    </QueryClientProvider>,
  );
}

/** Drive the page into an export-ready state: video picked, mp4 checked, folder set. */
async function arrangeReadyExport(): Promise<void> {
  const radio = (await screen.findByRole("radio", {
    name: "Export clip.mp4",
  })) as HTMLInputElement;
  // The radio stays disabled until the per-row render-jobs query resolves.
  await waitFor(() => {
    expect(radio.disabled).toBe(false);
  });
  fireEvent.click(radio);
  fireEvent.click(
    screen.getByRole("checkbox", { name: "MP4 video (rendered file)" }),
  );
  pickDirectoryMock.mockResolvedValue("/exports/out");
  fireEvent.click(screen.getByRole("button", { name: "Browse…" }));
  await screen.findByText("/exports/out");
}

beforeEach(() => {
  vi.clearAllMocks();
  useAppStore.setState({ activeProjectId: "proj-1" });
  listVideoRecordsMock.mockResolvedValue([makeVideo()]);
  getJobRenderJobsMock.mockResolvedValue([makeRenderJob()]);
});

afterEach(() => {
  cleanup();
});

describe("no active project", () => {
  it("renders an empty state instead of fetching videos", () => {
    useAppStore.setState({ activeProjectId: null });

    renderPage();

    expect(
      screen.getByText("Open a project to export its videos"),
    ).toBeDefined();
    expect(listVideoRecordsMock).not.toHaveBeenCalled();
  });
});

describe("video readiness posture", () => {
  it("enables a video that has a completed render", async () => {
    renderPage();

    const radio = await screen.findByRole("radio", { name: "Export clip.mp4" });
    await waitFor(() => {
      expect((radio as HTMLInputElement).disabled).toBe(false);
    });
    expect(
      screen.queryByText(/No completed render yet/),
    ).toBeNull();
  });

  it("disables a video whose render is not completed, with a hint", async () => {
    getJobRenderJobsMock.mockResolvedValue([
      makeRenderJob({ completed: false }),
    ]);

    renderPage();

    const radio = await screen.findByRole("radio", { name: "Export clip.mp4" });
    await waitFor(() => {
      expect(
        screen.getByText(
          "No completed render yet — run the pipeline to completion first.",
        ),
      ).toBeDefined();
    });
    expect((radio as HTMLInputElement).disabled).toBe(true);
  });

  it("disables a video with no linked job without fetching render records", async () => {
    listVideoRecordsMock.mockResolvedValue([makeVideo({ jobId: null })]);

    renderPage();

    const radio = await screen.findByRole("radio", { name: "Export clip.mp4" });
    expect((radio as HTMLInputElement).disabled).toBe(true);
    expect(
      screen.getByText(
        "No completed render yet — run the pipeline to completion first.",
      ),
    ).toBeDefined();
    expect(getJobRenderJobsMock).not.toHaveBeenCalled();
  });

  it("shows the empty state when the project has no videos", async () => {
    listVideoRecordsMock.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText("No videos yet")).toBeDefined();
  });
});

describe("artifact selection", () => {
  it("offers all seven ADR-0018 artifacts as checkboxes, initially unchecked", async () => {
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(7);
    for (const checkbox of checkboxes) {
      expect((checkbox as HTMLInputElement).checked).toBe(false);
    }
    for (const label of [
      "MP4 video (rendered file)",
      "MOV video (remux)",
      "MKV video (remux)",
      "WAV dub audio",
      "MP3 dub audio",
      "SRT subtitles",
      "VTT subtitles",
    ]) {
      expect(screen.getByRole("checkbox", { name: label })).toBeDefined();
    }
  });

  it("toggles an artifact on and off", async () => {
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    const mp4 = screen.getByRole("checkbox", {
      name: "MP4 video (rendered file)",
    }) as HTMLInputElement;
    fireEvent.click(mp4);
    expect(mp4.checked).toBe(true);
    fireEvent.click(mp4);
    expect(mp4.checked).toBe(false);
  });
});

describe("subtitle-mode picker", () => {
  it("is disabled (khmer preselected) until a subtitle artifact is checked", async () => {
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    const khmer = screen.getByRole("radio", { name: "Khmer" }) as HTMLInputElement;
    const original = screen.getByRole("radio", {
      name: "Original",
    }) as HTMLInputElement;
    const bilingual = screen.getByRole("radio", {
      name: "Bilingual",
    }) as HTMLInputElement;
    expect(khmer.checked).toBe(true);
    expect(khmer.disabled).toBe(true);
    expect(original.disabled).toBe(true);
    expect(bilingual.disabled).toBe(true);
    expect(
      screen.getByText("Only used when SRT or VTT subtitles are selected."),
    ).toBeDefined();

    fireEvent.click(screen.getByRole("checkbox", { name: "SRT subtitles" }));

    expect(khmer.disabled).toBe(false);
    expect(original.disabled).toBe(false);
    expect(bilingual.disabled).toBe(false);
    expect(
      screen.queryByText("Only used when SRT or VTT subtitles are selected."),
    ).toBeNull();
  });

  it("is also enabled by the vtt artifact", async () => {
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    fireEvent.click(screen.getByRole("checkbox", { name: "VTT subtitles" }));

    expect(
      (screen.getByRole("radio", { name: "Bilingual" }) as HTMLInputElement)
        .disabled,
    ).toBe(false);
  });
});

describe("destination folder", () => {
  it("shows the directory chosen through pickDirectory", async () => {
    pickDirectoryMock.mockResolvedValue("/exports/out");
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    fireEvent.click(screen.getByRole("button", { name: "Browse…" }));

    expect(await screen.findByText("/exports/out")).toBeDefined();
    expect(pickDirectoryMock).toHaveBeenCalledOnce();
  });

  it("keeps the previous choice when the picker is cancelled", async () => {
    pickDirectoryMock.mockResolvedValueOnce("/exports/out");
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    fireEvent.click(screen.getByRole("button", { name: "Browse…" }));
    await screen.findByText("/exports/out");

    pickDirectoryMock.mockResolvedValueOnce(null);
    fireEvent.click(screen.getByRole("button", { name: "Browse…" }));

    await waitFor(() => {
      expect(pickDirectoryMock).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByText("/exports/out")).toBeDefined();
  });

  it("surfaces a picker failure", async () => {
    pickDirectoryMock.mockRejectedValue(
      new ApiError({
        code: "IPC_CHANNEL_MISSING",
        message: "The native directory picker is only available in Electron.",
        recoverable: false,
      }),
    );
    renderPage();
    await screen.findByRole("radio", { name: "Export clip.mp4" });

    fireEvent.click(screen.getByRole("button", { name: "Browse…" }));

    expect(
      await screen.findByText("The directory picker could not be opened."),
    ).toBeDefined();
  });
});

describe("export flow", () => {
  const exportResponse: VideoExportResponse = {
    artifacts: [
      {
        artifact: "mp4",
        success: true,
        filename: "clip.mp4",
        overwritten: true,
        reason: null,
      },
      {
        artifact: "srt",
        success: false,
        filename: "clip.khmer.srt",
        overwritten: false,
        reason: "No subtitle assets exist for this video yet.",
      },
    ],
  };

  it("keeps the Export button disabled until video, artifact, and folder are chosen", async () => {
    renderPage();
    const exportButton = (await screen.findByRole("button", {
      name: "Export",
    })) as HTMLButtonElement;
    expect(exportButton.disabled).toBe(true);

    await arrangeReadyExport();

    expect(exportButton.disabled).toBe(false);
  });

  it("fires the mutation with the chosen video, artifacts, mode, and folder", async () => {
    exportVideoMock.mockResolvedValue(exportResponse);
    renderPage();
    await arrangeReadyExport();
    fireEvent.click(screen.getByRole("checkbox", { name: "SRT subtitles" }));
    fireEvent.click(screen.getByRole("radio", { name: "Bilingual" }));

    fireEvent.click(screen.getByRole("button", { name: "Export" }));

    await waitFor(() => {
      expect(exportVideoMock).toHaveBeenCalledExactlyOnceWith("video-1", {
        destinationPath: "/exports/out",
        artifacts: ["mp4", "srt"],
        subtitleMode: "bilingual",
      });
    });
  });

  it("shows the per-artifact results, including the overwrite note and a failure reason", async () => {
    exportVideoMock.mockResolvedValue(exportResponse);
    renderPage();
    await arrangeReadyExport();
    fireEvent.click(screen.getByRole("checkbox", { name: "SRT subtitles" }));

    fireEvent.click(screen.getByRole("button", { name: "Export" }));

    const results = await screen.findByRole("list", { name: "Export results" });
    // The artifact names render uppercase via CSS only; textContent
    // keeps the wire-format lowercase names.
    expect(results.textContent).toContain("mp4 — exported");
    expect(results.textContent).toContain("clip.mp4");
    expect(results.textContent).toContain("(replaced an existing file)");
    expect(results.textContent).toContain("srt — failed");
    expect(results.textContent).toContain("clip.khmer.srt");
    expect(results.textContent).toContain(
      "No subtitle assets exist for this video yet.",
    );
  });

  it("surfaces a request-level error (409 EXPORT_NOT_READY)", async () => {
    exportVideoMock.mockRejectedValue(
      new ApiError({
        code: "EXPORT_NOT_READY",
        message: "The video has no completed render to export yet.",
        recoverable: true,
      }),
    );
    renderPage();
    await arrangeReadyExport();

    fireEvent.click(screen.getByRole("button", { name: "Export" }));

    expect(
      await screen.findByText(
        "The video has no completed render to export yet.",
      ),
    ).toBeDefined();
    expect(
      screen.queryByRole("list", { name: "Export results" }),
    ).toBeNull();
  });
});
