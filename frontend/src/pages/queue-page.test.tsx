/**
 * Queue page component tests (ADR-0006: jsdom + React Testing Library;
 * part 06 "Mock IPC during frontend tests"). The service layer is mocked;
 * the TanStack Query hooks run for real, so the tests cover the full page
 * workflow: queue status summary, status filtering, per-job actions
 * (start/pause/resume/cancel/retry) gated by the ADR-0008 status machine,
 * and the loading/error/empty states.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { QueuePage } from "@/pages/queue-page";
import { ApiError } from "@/services/api-error";
import {
  cancelJob,
  getJobRenderJobs,
  getQueueStatus,
  listJobRecords,
  pauseJob,
  resumeJob,
  retryJob,
  startJob,
} from "@/services/queue-service";
import type { Job, QueueStatus, RenderJob } from "@/types/queue";

vi.mock("@/services/queue-service", () => ({
  cancelJob: vi.fn(),
  getJobRenderJobs: vi.fn(),
  getQueueStatus: vi.fn(),
  listJobRecords: vi.fn(),
  pauseJob: vi.fn(),
  resumeJob: vi.fn(),
  retryJob: vi.fn(),
  startJob: vi.fn(),
}));

const listJobRecordsMock = vi.mocked(listJobRecords);
const getJobRenderJobsMock = vi.mocked(getJobRenderJobs);
const getQueueStatusMock = vi.mocked(getQueueStatus);
const startJobMock = vi.mocked(startJob);
const pauseJobMock = vi.mocked(pauseJob);
const resumeJobMock = vi.mocked(resumeJob);
const cancelJobMock = vi.mocked(cancelJob);
const retryJobMock = vi.mocked(retryJob);

function makeJob(overrides: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    videoId: "video-1",
    status: "waiting",
    stage: "validate",
    progress: 0,
    priority: 10,
    retryCount: 0,
    errorCode: null,
    errorMessage: null,
    createdAt: "2026-07-06T09:00:00Z",
    updatedAt: "2026-07-06T09:00:00Z",
    ...overrides,
  };
}

const emptyQueueStatus: QueueStatus = {
  countsByStatus: {},
  runningJobIds: {},
  waitingCount: 0,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <QueuePage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  getQueueStatusMock.mockResolvedValue(emptyQueueStatus);
  getJobRenderJobsMock.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("job list", () => {
  it("renders jobs with status, stage, and progress", async () => {
    listJobRecordsMock.mockResolvedValue([
      makeJob({ status: "running", stage: "translation", progress: 42.4 }),
    ]);

    renderPage();

    const list = await screen.findByRole("list", { name: "Jobs" });
    expect(list.textContent).toContain("Running");
    expect(list.textContent).toContain("Translation");
    expect(list.textContent).toContain("42%");
  });

  it("shows the empty state when no jobs exist", async () => {
    listJobRecordsMock.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText("No jobs yet")).toBeDefined();
  });

  it("shows the error state with a retry action when loading fails", async () => {
    listJobRecordsMock
      .mockRejectedValueOnce(
        new ApiError({
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        }),
      )
      .mockResolvedValueOnce([makeJob()]);

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("could not be loaded");

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await screen.findByRole("list", { name: "Jobs" });
  });

  it("filters the list by status", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob()]);

    renderPage();
    await screen.findByRole("list", { name: "Jobs" });

    fireEvent.click(screen.getByRole("button", { name: "Running" }));

    await waitFor(() => {
      expect(listJobRecordsMock).toHaveBeenCalledWith(
        "running",
        expect.any(AbortSignal),
      );
    });
  });
});

describe("queue status summary", () => {
  it("shows counts by status and waiting count", async () => {
    listJobRecordsMock.mockResolvedValue([]);
    getQueueStatusMock.mockResolvedValue({
      countsByStatus: { waiting: 2, running: 1 },
      runningJobIds: { ai: ["job-1"] },
      waitingCount: 2,
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("2 waiting to run")).toBeDefined();
    });
    expect(screen.getByText("ai pipeline: 1 running")).toBeDefined();
  });
});

describe("job actions", () => {
  it("starts a created job", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "created" })]);
    startJobMock.mockResolvedValue(makeJob({ status: "waiting" }));

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Start" }));

    await waitFor(() => {
      expect(startJobMock).toHaveBeenCalledExactlyOnceWith("job-1");
    });
  });

  it("pauses a running job", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "running" })]);
    pauseJobMock.mockResolvedValue(null);

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Pause" }));

    await waitFor(() => {
      expect(pauseJobMock).toHaveBeenCalledExactlyOnceWith("job-1");
    });
  });

  it("resumes a paused job", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "paused" })]);
    resumeJobMock.mockResolvedValue(makeJob({ status: "waiting" }));

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Resume" }));

    await waitFor(() => {
      expect(resumeJobMock).toHaveBeenCalledExactlyOnceWith("job-1");
    });
  });

  it("cancels a waiting job", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "waiting" })]);
    cancelJobMock.mockResolvedValue(null);

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(cancelJobMock).toHaveBeenCalledExactlyOnceWith("job-1");
    });
  });

  it("retries a failed job and surfaces its error message", async () => {
    listJobRecordsMock.mockResolvedValue([
      makeJob({
        status: "failed",
        errorCode: "PROVIDER_UNAVAILABLE",
        errorMessage: "The provider did not respond.",
      }),
    ]);
    retryJobMock.mockResolvedValue(makeJob({ status: "waiting" }));

    renderPage();
    expect(
      await screen.findByText(/The provider did not respond\./),
    ).toBeDefined();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() => {
      expect(retryJobMock).toHaveBeenCalledExactlyOnceWith("job-1");
    });
  });

  it("offers no actions for a terminal job", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "completed" })]);

    renderPage();

    await screen.findByRole("list", { name: "Jobs" });
    expect(screen.getByText("No actions")).toBeDefined();
  });

  it("shows a structured error when an action fails", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "created" })]);
    startJobMock.mockRejectedValue(
      new ApiError({
        code: "QUEUE_BUSY",
        message: "Job cannot move from 'created' to 'waiting' right now.",
        recoverable: true,
      }),
    );

    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Start" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("cannot move from");
  });
});

describe("completed job render output (Phase 16 WP-3; ADR-0016)", () => {
  const renderJob: RenderJob = {
    id: "render-1",
    jobId: "job-1",
    encoder: "h264_nvenc",
    preset: "standard",
    outputPath: "media/video-1/rendering/job-1.mp4",
    completed: true,
    renderDurationMs: 4200,
    createdAt: "2026-07-10T09:00:00Z",
    updatedAt: "2026-07-10T09:00:00Z",
  };

  it("surfaces a completed job's latest render output", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "completed" })]);
    getJobRenderJobsMock.mockResolvedValue([renderJob]);

    renderPage();

    const list = await screen.findByRole("list", { name: "Jobs" });
    expect(await screen.findByText("Render output")).toBeDefined();
    expect(list.textContent).toContain("h264_nvenc");
    expect(list.textContent).toContain("standard preset");
    expect(list.textContent).toContain("rendered in 4.2s");
    expect(list.textContent).toContain("media/video-1/rendering/job-1.mp4");
    expect(getJobRenderJobsMock).toHaveBeenCalledExactlyOnceWith(
      "job-1",
      expect.any(AbortSignal),
    );
  });

  it("never fetches render records for a job that is not completed", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "running" })]);

    renderPage();

    await screen.findByRole("list", { name: "Jobs" });
    expect(getJobRenderJobsMock).not.toHaveBeenCalled();
    expect(screen.queryByText("Render output")).toBeNull();
  });

  it("shows no render output block for a completed job without render records", async () => {
    listJobRecordsMock.mockResolvedValue([makeJob({ status: "completed" })]);
    getJobRenderJobsMock.mockResolvedValue([]);

    renderPage();

    await screen.findByRole("list", { name: "Jobs" });
    await waitFor(() => {
      expect(getJobRenderJobsMock).toHaveBeenCalled();
    });
    expect(screen.queryByText("Render output")).toBeNull();
  });
});
