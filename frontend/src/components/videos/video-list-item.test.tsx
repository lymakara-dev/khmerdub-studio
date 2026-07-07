/**
 * Video list item component tests (ADR-0006: jsdom + React Testing
 * Library; part 06 "Mock IPC during frontend tests"). Phase 7 WP-4's
 * version of this component had no dedicated test file (it was covered
 * through `videos-page.test.tsx`'s list-rendering cases); Phase 8 WP-4
 * gives it one, since the thumbnail-decode / job-status-badge behavior
 * added here benefits from per-case asset/job data that would otherwise
 * bloat the page-level suite. The service layer (`video-service`,
 * `queue-service`) is mocked; the `useVideoAssets`/`useJob` TanStack
 * Query hooks run for real, matching every other component/page test in
 * this codebase.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VideoListItem } from "@/components/videos/video-list-item";
import { getVideoAssets } from "@/services/video-service";
import { getJobRecord } from "@/services/queue-service";
import type { Job } from "@/types/queue";
import type { Video, VideoAsset } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  getVideoAssets: vi.fn(),
}));

vi.mock("@/services/queue-service", () => ({
  getJobRecord: vi.fn(),
}));

const getVideoAssetsMock = vi.mocked(getVideoAssets);
const getJobRecordMock = vi.mocked(getJobRecord);

function makeVideo(overrides: Partial<Video> = {}): Video {
  return {
    id: "video-1",
    projectId: "proj-1",
    filename: "clip.mp4",
    width: 1920,
    height: 1080,
    fps: 29.97,
    durationMs: 65_000,
    videoCodec: "h264",
    audioCodec: "aac",
    checksum: "checksum-1",
    jobId: "job-1",
    ...overrides,
  };
}

function makeJob(overrides: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    videoId: "video-1",
    status: "created",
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

function makeAsset(overrides: Partial<VideoAsset> = {}): VideoAsset {
  return {
    id: "asset-1",
    assetType: "thumbnail",
    contentBase64: "ZmFrZS1qcGVn",
    ...overrides,
  };
}

function renderItem(video: Video, onDelete: (video: Video) => void = vi.fn()) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <ul>{children}</ul>
        </MemoryRouter>
      </QueryClientProvider>
    );
  }
  return render(<VideoListItem video={video} onDelete={onDelete} />, {
    wrapper: Wrapper,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  getVideoAssetsMock.mockResolvedValue([]);
  getJobRecordMock.mockResolvedValue(makeJob());
});

afterEach(() => {
  cleanup();
});

describe("thumbnail", () => {
  it("renders the placeholder icon while there is no thumbnail asset yet", async () => {
    getVideoAssetsMock.mockResolvedValue([]);

    const { container } = renderItem(makeVideo());

    await waitFor(() => {
      expect(getVideoAssetsMock).toHaveBeenCalledExactlyOnceWith(
        "video-1",
        expect.any(AbortSignal),
      );
    });
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("renders the placeholder when the asset list has no thumbnail entry", async () => {
    getVideoAssetsMock.mockResolvedValue([
      makeAsset({ id: "asset-2", assetType: "audio", contentBase64: "d2F2" }),
    ]);

    const { container } = renderItem(makeVideo());

    await waitFor(() => {
      expect(getVideoAssetsMock).toHaveBeenCalled();
    });
    expect(container.querySelector("img")).toBeNull();
  });

  it("decodes and renders the real thumbnail once the asset exists", async () => {
    getVideoAssetsMock.mockResolvedValue([makeAsset()]);

    const { container } = renderItem(makeVideo());

    await waitFor(() => {
      const img = container.querySelector("img");
      expect(img).not.toBeNull();
    });
    const img = container.querySelector("img") as HTMLImageElement;
    expect(img.src).toBe("data:image/jpeg;base64,ZmFrZS1qcGVn");
  });
});

describe("job status badge", () => {
  it("renders the status label and a link to the Queue page for a linked job", async () => {
    getJobRecordMock.mockResolvedValue(makeJob({ status: "running" }));

    renderItem(makeVideo({ jobId: "job-1" }));

    expect(await screen.findByText("Running")).toBeDefined();
    const link = screen.getByRole("link", { name: "View in Queue" });
    expect(link.getAttribute("href")).toBe("/queue");
    expect(getJobRecordMock).toHaveBeenCalledExactlyOnceWith(
      "job-1",
      expect.any(AbortSignal),
    );
  });

  it("renders nothing extra when the video has no linked job", async () => {
    renderItem(makeVideo({ jobId: null }));

    await waitFor(() => {
      expect(getVideoAssetsMock).toHaveBeenCalled();
    });
    expect(getJobRecordMock).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "View in Queue" })).toBeNull();
  });

  it("renders the failed badge with the destructive style", async () => {
    getJobRecordMock.mockResolvedValue(makeJob({ status: "failed" }));

    renderItem(makeVideo({ jobId: "job-1" }));

    const badge = await screen.findByText("Failed");
    expect(badge.className).toContain("text-destructive");
  });
});
