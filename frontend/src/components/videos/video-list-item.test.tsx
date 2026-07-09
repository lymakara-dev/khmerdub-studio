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
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VideoListItem } from "@/components/videos/video-list-item";
import { getVideoAssets } from "@/services/video-service";
import { getJobRecord } from "@/services/queue-service";
import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
} from "@/services/transcript-service";
import type { Job } from "@/types/queue";
import type {
  Speaker,
  Transcript,
  TranscriptSegment,
  Translation,
  TtsOutput,
} from "@/types/transcript";
import type { Video, VideoAsset } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  getVideoAssets: vi.fn(),
}));

vi.mock("@/services/queue-service", () => ({
  getJobRecord: vi.fn(),
}));

vi.mock("@/services/transcript-service", () => ({
  getTranscriptSegments: vi.fn(),
  getTranscriptSpeakers: vi.fn(),
  getTranscriptTranslations: vi.fn(),
  getTranscriptTtsOutputs: vi.fn(),
  listTranscripts: vi.fn(),
}));

const getVideoAssetsMock = vi.mocked(getVideoAssets);
const getJobRecordMock = vi.mocked(getJobRecord);
const listTranscriptsMock = vi.mocked(listTranscripts);
const getTranscriptSegmentsMock = vi.mocked(getTranscriptSegments);
const getTranscriptSpeakersMock = vi.mocked(getTranscriptSpeakers);
const getTranscriptTranslationsMock = vi.mocked(getTranscriptTranslations);
const getTranscriptTtsOutputsMock = vi.mocked(getTranscriptTtsOutputs);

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

function makeTranscript(overrides: Partial<Transcript> = {}): Transcript {
  return {
    id: "transcript-1",
    videoId: "video-1",
    provider: "faster-whisper",
    language: "en",
    confidence: 0.92,
    ...overrides,
  };
}

function makeSegment(overrides: Partial<TranscriptSegment> = {}): TranscriptSegment {
  return {
    id: "segment-1",
    sequence: 0,
    startMs: 0,
    endMs: 1500,
    text: "Hello there.",
    speakerId: null,
    confidence: 0.88,
    ...overrides,
  };
}

function makeSpeaker(overrides: Partial<Speaker> = {}): Speaker {
  return {
    id: "speaker-1",
    label: "SPEAKER_00",
    estimatedGender: "male",
    confidence: 0.75,
    ...overrides,
  };
}

function makeTranslation(overrides: Partial<Translation> = {}): Translation {
  return {
    id: "translation-1",
    segmentId: "segment-1",
    sourceText: "Hello there.",
    translatedText: "សួស្តី។",
    provider: "ollama",
    reviewed: false,
    glossaryVersion: null,
    ...overrides,
  };
}

function makeTtsOutput(overrides: Partial<TtsOutput> = {}): TtsOutput {
  return {
    id: "tts-output-1",
    segmentId: "segment-1",
    durationMs: 1200,
    contentBase64: "UklGRg==",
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
  listTranscriptsMock.mockResolvedValue([]);
  getTranscriptSegmentsMock.mockResolvedValue([]);
  getTranscriptSpeakersMock.mockResolvedValue([]);
  getTranscriptTranslationsMock.mockResolvedValue([]);
  getTranscriptTtsOutputsMock.mockResolvedValue([]);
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

describe("transcript disclosure (Phase 9 WP-4; ADR-0011)", () => {
  it("renders no disclosure when the video has no transcript yet", async () => {
    listTranscriptsMock.mockResolvedValue([]);

    renderItem(makeVideo());

    await waitFor(() => {
      expect(listTranscriptsMock).toHaveBeenCalled();
    });
    expect(screen.queryByRole("button", { name: /Transcript/ })).toBeNull();
  });

  it("shows the detected language on the disclosure button once a transcript exists", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript({ language: "km" })]);

    renderItem(makeVideo());

    expect(await screen.findByRole("button", { name: "Transcript (km)" })).toBeDefined();
    expect(getTranscriptSegmentsMock).not.toHaveBeenCalled();
  });

  it("links to the Phase 14 review page once a transcript exists", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);

    renderItem(makeVideo({ id: "video-1" }));

    const link = await screen.findByRole("link", { name: /review & edit/i });
    expect(link.getAttribute("href")).toBe("/timeline/video-1");
  });

  it("fetches and renders segments in order with timestamps, text, and confidence when expanded", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ id: "segment-1", sequence: 0, startMs: 0, endMs: 1500, text: "Hello there." }),
      makeSegment({
        id: "segment-2",
        sequence: 1,
        startMs: 1500,
        endMs: 3200,
        text: "How are you?",
        confidence: null,
      }),
    ]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(getTranscriptSegmentsMock).toHaveBeenCalledExactlyOnceWith(
        "transcript-1",
        expect.any(AbortSignal),
      );
    });

    const firstSegment = await screen.findByText("Hello there.");
    const secondSegment = await screen.findByText("How are you?");
    expect(
      firstSegment.compareDocumentPosition(secondSegment) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.getByText("88% confidence")).toBeDefined();
    expect(screen.getByText(/^0:00/)).toBeDefined();
  });

  it("collapses the segment list when the disclosure is toggled closed", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([makeSegment()]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);
    await screen.findByText("Hello there.");

    fireEvent.click(toggle);

    expect(screen.queryByText("Hello there.")).toBeNull();
  });
});

describe("speaker labels (Phase 10 WP-4; ADR-0012)", () => {
  it("shows the speaker's label and gender for a segment with a resolvable speaker", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ speakerId: "speaker-1" }),
    ]);
    getTranscriptSpeakersMock.mockResolvedValue([
      makeSpeaker({ id: "speaker-1", label: "SPEAKER_00", estimatedGender: "male" }),
    ]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(getTranscriptSpeakersMock).toHaveBeenCalledExactlyOnceWith(
        "transcript-1",
        expect.any(AbortSignal),
      );
    });
    expect(await screen.findByText("SPEAKER_00 · male")).toBeDefined();
  });

  it("shows nothing extra for a segment with a null speakerId", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([makeSegment({ speakerId: null })]);
    getTranscriptSpeakersMock.mockResolvedValue([]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await screen.findByText("Hello there.");
    expect(screen.queryByText(/SPEAKER_/)).toBeNull();
  });

  it("shows just the label, with no gender suffix, for a fallback-shaped speaker", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ speakerId: "speaker-1" }),
    ]);
    getTranscriptSpeakersMock.mockResolvedValue([
      makeSpeaker({
        id: "speaker-1",
        label: "SPEAKER_00",
        estimatedGender: null,
        confidence: null,
      }),
    ]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    expect(await screen.findByText("SPEAKER_00")).toBeDefined();
    expect(screen.queryByText(/SPEAKER_00 ·/)).toBeNull();
  });
});

describe("segment translations (Phase 11 WP-4; ADR-0013)", () => {
  it("shows the segment's Khmer translation when one matches its segment id", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ id: "segment-1", text: "Hello there." }),
    ]);
    getTranscriptTranslationsMock.mockResolvedValue([
      makeTranslation({ segmentId: "segment-1", translatedText: "សួស្តី។" }),
    ]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(getTranscriptTranslationsMock).toHaveBeenCalledExactlyOnceWith(
        "transcript-1",
        expect.any(AbortSignal),
      );
    });
    expect(await screen.findByText("Khmer: សួស្តី។")).toBeDefined();
  });

  it("shows nothing extra for a segment with no matching translation yet", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ id: "segment-1", text: "Hello there." }),
    ]);
    getTranscriptTranslationsMock.mockResolvedValue([]);

    renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await screen.findByText("Hello there.");
    expect(screen.queryByText(/Khmer:/)).toBeNull();
  });
});

describe("segment TTS audio (Phase 13 WP-4; ADR-0015)", () => {
  it("renders an inline audio player when a TTS output matches its segment id", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ id: "segment-1", text: "Hello there." }),
    ]);
    getTranscriptTtsOutputsMock.mockResolvedValue([
      makeTtsOutput({ segmentId: "segment-1", contentBase64: "UklGRg==" }),
    ]);

    const { container } = renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await waitFor(() => {
      expect(getTranscriptTtsOutputsMock).toHaveBeenCalledExactlyOnceWith(
        "transcript-1",
        expect.any(AbortSignal),
      );
    });
    await screen.findByText("Hello there.");
    const audio = container.querySelector("audio");
    expect(audio).not.toBeNull();
    expect(audio?.getAttribute("src")).toBe("data:audio/wav;base64,UklGRg==");
  });

  it("renders no audio player for a segment with no matching TTS output yet", async () => {
    listTranscriptsMock.mockResolvedValue([makeTranscript()]);
    getTranscriptSegmentsMock.mockResolvedValue([
      makeSegment({ id: "segment-1", text: "Hello there." }),
    ]);
    getTranscriptTtsOutputsMock.mockResolvedValue([]);

    const { container } = renderItem(makeVideo());

    const toggle = await screen.findByRole("button", { name: "Transcript (en)" });
    fireEvent.click(toggle);

    await screen.findByText("Hello there.");
    expect(container.querySelector("audio")).toBeNull();
  });
});
