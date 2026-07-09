/**
 * TimelineVideoPage tests (ADR-0006: jsdom + React Testing Library;
 * Phase 14 review workflow). The service layer is mocked; TanStack
 * Query hooks run for real, matching every other page test here.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TimelineVideoPage } from "@/pages/timeline-video-page";
import { getVideoRecord, getVideoAssets } from "@/services/video-service";
import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
} from "@/services/transcript-service";
import type { Transcript, TranscriptSegment } from "@/types/transcript";
import type { Video } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  getVideoRecord: vi.fn(),
  getVideoAssets: vi.fn(),
}));

vi.mock("@/services/transcript-service", () => ({
  getTranscriptSegments: vi.fn(),
  getTranscriptSpeakers: vi.fn(),
  getTranscriptTranslations: vi.fn(),
  getTranscriptTtsOutputs: vi.fn(),
  listTranscripts: vi.fn(),
}));

const getVideoRecordMock = vi.mocked(getVideoRecord);
const getVideoAssetsMock = vi.mocked(getVideoAssets);
const listTranscriptsMock = vi.mocked(listTranscripts);
const getTranscriptSegmentsMock = vi.mocked(getTranscriptSegments);
const getTranscriptSpeakersMock = vi.mocked(getTranscriptSpeakers);
const getTranscriptTranslationsMock = vi.mocked(getTranscriptTranslations);
const getTranscriptTtsOutputsMock = vi.mocked(getTranscriptTtsOutputs);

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

const transcript: Transcript = {
  id: "transcript-1",
  videoId: "video-1",
  provider: "faster-whisper",
  language: "en",
  confidence: 0.9,
};

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 0,
  endMs: 1_500,
  text: "Hello there.",
  speakerId: null,
  confidence: 0.9,
};

function renderPage(videoId: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/timeline/${videoId}`]}>
        <Routes>
          <Route path="/timeline/:videoId" element={<TimelineVideoPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  getVideoRecordMock.mockResolvedValue(video);
  getVideoAssetsMock.mockResolvedValue([]);
  listTranscriptsMock.mockResolvedValue([transcript]);
  getTranscriptSegmentsMock.mockResolvedValue([segment]);
  getTranscriptSpeakersMock.mockResolvedValue([]);
  getTranscriptTranslationsMock.mockResolvedValue([]);
  getTranscriptTtsOutputsMock.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
});

describe("TimelineVideoPage", () => {
  it("shows the video's filename as the page heading", async () => {
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /episode\.mp4/i })).not.toBeNull();
    });
  });

  it("renders the segment list once loaded", async () => {
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByText("Hello there.")).not.toBeNull();
    });
  });

  it("shows an empty state when the video has no transcript yet", async () => {
    listTranscriptsMock.mockResolvedValue([]);
    renderPage("video-1");
    await waitFor(() => {
      expect(screen.getByText(/no transcript/i)).not.toBeNull();
    });
  });
});
