/**
 * TimelinePage tests (ADR-0006: jsdom + React Testing Library; Phase 14
 * review workflow). Mirrors `videos-page.test.tsx`'s no-active-project
 * gate and list-rendering pattern.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TimelinePage } from "@/pages/timeline-page";
import { listVideoRecords } from "@/services/video-service";
import { useAppStore } from "@/store/app-store";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  listVideoRecords: vi.fn(),
}));

const listVideoRecordsMock = vi.mocked(listVideoRecords);

const video: Video = {
  id: "video-1",
  projectId: "project-1",
  filename: "episode.mp4",
  width: 1920,
  height: 1080,
  fps: 29.97,
  durationMs: 90_000,
  videoCodec: "h264",
  audioCodec: "aac",
  checksum: "abc123",
  jobId: null,
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TimelinePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useAppStore.setState({ activeProjectId: null });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("TimelinePage", () => {
  it("prompts to open a project when none is active", () => {
    renderPage();
    expect(screen.getByText(/open a project/i)).not.toBeNull();
    expect(listVideoRecordsMock).not.toHaveBeenCalled();
  });

  it("lists the active project's videos, each linking to its review page", async () => {
    useAppStore.setState({ activeProjectId: "project-1" });
    listVideoRecordsMock.mockResolvedValue([video]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText("episode.mp4")).not.toBeNull();
    });
    const link = screen.getByRole("link", { name: /episode\.mp4/i });
    expect(link.getAttribute("href")).toBe("/timeline/video-1");
  });

  it("shows an empty state when the project has no videos", async () => {
    useAppStore.setState({ activeProjectId: "project-1" });
    listVideoRecordsMock.mockResolvedValue([]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText(/no videos/i)).not.toBeNull();
    });
  });
});
