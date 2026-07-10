/**
 * Render-output summary component tests (Phase 16 WP-3; ADR-0016 "Read
 * API and frontend surface"; ADR-0006: jsdom + React Testing Library).
 * The service layer is mocked; the TanStack Query hook runs for real.
 * Display only — the component offers no actions, so the tests cover the
 * detail rendering (encoder, preset, duration, selectable output path),
 * the latest-record selection, and the empty/error states.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RenderOutputSummary } from "@/components/queue/render-output";
import { ApiError } from "@/services/api-error";
import { getJobRenderJobs } from "@/services/queue-service";
import type { RenderJob } from "@/types/queue";

vi.mock("@/services/queue-service", () => ({
  getJobRenderJobs: vi.fn(),
}));

const getJobRenderJobsMock = vi.mocked(getJobRenderJobs);

function makeRenderJob(overrides: Partial<RenderJob> = {}): RenderJob {
  return {
    id: "render-1",
    jobId: "job-1",
    encoder: "h264_nvenc",
    preset: "standard",
    outputPath: "media/video-1/rendering/job-1.mp4",
    completed: true,
    renderDurationMs: 4200,
    createdAt: "2026-07-10T09:00:00Z",
    updatedAt: "2026-07-10T09:00:00Z",
    ...overrides,
  };
}

function renderSummary(jobId = "job-1") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <RenderOutputSummary jobId={jobId} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("RenderOutputSummary", () => {
  it("shows the encoder, preset, duration, and output path of the render record", async () => {
    getJobRenderJobsMock.mockResolvedValue([makeRenderJob()]);

    renderSummary();

    expect(await screen.findByText("Render output")).toBeDefined();
    expect(screen.getByText("h264_nvenc")).toBeDefined();
    expect(screen.getByText("standard preset")).toBeDefined();
    expect(screen.getByText("rendered in 4.2s")).toBeDefined();
    expect(screen.getByText("media/video-1/rendering/job-1.mp4")).toBeDefined();
    expect(getJobRenderJobsMock).toHaveBeenCalledExactlyOnceWith(
      "job-1",
      expect.any(AbortSignal),
    );
  });

  it("renders the output path as selectable text with no action button", async () => {
    getJobRenderJobsMock.mockResolvedValue([makeRenderJob()]);

    renderSummary();

    const path = await screen.findByText("media/video-1/rendering/job-1.mp4");
    // No jest-dom in this repo: native class/query assertions only.
    expect(path.className.includes("select-all")).toBe(true);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
  });

  it("surfaces the latest record when several exist", async () => {
    getJobRenderJobsMock.mockResolvedValue([
      makeRenderJob({ id: "render-1", encoder: "libx264", preset: "draft" }),
      makeRenderJob({ id: "render-2", encoder: "h264_nvenc", preset: "high_quality" }),
    ]);

    renderSummary();

    expect(await screen.findByText("h264_nvenc")).toBeDefined();
    expect(screen.getByText("high_quality preset")).toBeDefined();
    expect(screen.queryByText("libx264")).toBeNull();
  });

  it("omits the duration when render_duration_ms is null", async () => {
    getJobRenderJobsMock.mockResolvedValue([
      makeRenderJob({ renderDurationMs: null }),
    ]);

    renderSummary();

    await screen.findByText("Render output");
    expect(screen.queryByText(/rendered in/)).toBeNull();
  });

  it("formats minute-scale durations as minutes and seconds", async () => {
    getJobRenderJobsMock.mockResolvedValue([
      makeRenderJob({ renderDurationMs: 125_000 }),
    ]);

    renderSummary();

    expect(await screen.findByText("rendered in 2m 05s")).toBeDefined();
  });

  it("renders nothing when the job has no render records", async () => {
    getJobRenderJobsMock.mockResolvedValue([]);

    const { container } = renderSummary();

    await vi.waitFor(() => {
      expect(getJobRenderJobsMock).toHaveBeenCalled();
    });
    expect(container.textContent).toBe("");
  });

  it("shows a muted notice when the render records cannot be loaded", async () => {
    getJobRenderJobsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );

    renderSummary();

    expect(
      await screen.findByText("The render output could not be loaded."),
    ).toBeDefined();
  });
});
