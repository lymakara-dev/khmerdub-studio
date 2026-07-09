/**
 * Transcript state hook tests (ADR-0006: jsdom + React Testing Library;
 * ADR-0011). Covers the part 06 state split (transcript/segment data is
 * TanStack Query server state, read-only) mirroring the relevant parts of
 * `use-videos.test.tsx`.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  TRANSCRIPTS_QUERY_KEY_PREFIX,
  transcriptSegmentsQueryKey,
  transcriptSpeakersQueryKey,
  transcriptTranslationsQueryKey,
  transcriptTtsOutputsQueryKey,
  transcriptsQueryKey,
  useTranscriptSegments,
  useTranscriptSpeakers,
  useTranscriptTranslations,
  useTranscriptTtsOutputs,
  useTranscripts,
  useUpdateTranslation,
} from "@/hooks/use-transcripts";
import { ApiError } from "@/services/api-error";
import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
  updateTranslation,
} from "@/services/transcript-service";
import type {
  Speaker,
  Transcript,
  TranscriptSegment,
  Translation,
  TtsOutput,
} from "@/types/transcript";

vi.mock("@/services/transcript-service", () => ({
  getTranscriptSegments: vi.fn(),
  getTranscriptSpeakers: vi.fn(),
  getTranscriptTranslations: vi.fn(),
  getTranscriptTtsOutputs: vi.fn(),
  listTranscripts: vi.fn(),
  updateTranslation: vi.fn(),
}));

const listTranscriptsMock = vi.mocked(listTranscripts);
const getTranscriptSegmentsMock = vi.mocked(getTranscriptSegments);
const getTranscriptSpeakersMock = vi.mocked(getTranscriptSpeakers);
const getTranscriptTranslationsMock = vi.mocked(getTranscriptTranslations);
const getTranscriptTtsOutputsMock = vi.mocked(getTranscriptTtsOutputs);
const updateTranslationMock = vi.mocked(updateTranslation);

const transcript: Transcript = {
  id: "transcript-1",
  videoId: "video-1",
  provider: "faster-whisper",
  language: "en",
  confidence: 0.92,
};

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 0,
  endMs: 1500,
  text: "Hello there.",
  speakerId: null,
  confidence: 0.88,
};

const speaker: Speaker = {
  id: "speaker-1",
  label: "SPEAKER_00",
  estimatedGender: "male",
  confidence: 0.75,
};

const translation: Translation = {
  id: "translation-1",
  segmentId: "segment-1",
  sourceText: "Hello there.",
  translatedText: "សួស្តី។",
  provider: "ollama",
  reviewed: false,
  glossaryVersion: null,
};

const ttsOutput: TtsOutput = {
  id: "tts-output-1",
  segmentId: "segment-1",
  durationMs: 1200,
  contentBase64: "UklGRg==",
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
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useTranscripts", () => {
  it("fetches a video's transcripts through the service layer", async () => {
    listTranscriptsMock.mockResolvedValue([transcript]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscripts("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([transcript]);
    expect(listTranscriptsMock).toHaveBeenCalledExactlyOnceWith(
      "video-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when videoId is empty", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscripts(""), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(listTranscriptsMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    listTranscriptsMock.mockRejectedValue(
      new ApiError({
        code: "VIDEO_NOT_FOUND",
        message: "The requested video does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscripts("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("VIDEO_NOT_FOUND");
  });
});

describe("useTranscriptSegments", () => {
  it("fetches a transcript's segments through the service layer", async () => {
    getTranscriptSegmentsMock.mockResolvedValue([segment]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSegments("transcript-1"), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([segment]);
    expect(getTranscriptSegmentsMock).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when transcriptId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSegments(null), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getTranscriptSegmentsMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    getTranscriptSegmentsMock.mockRejectedValue(
      new ApiError({
        code: "TRANSCRIPT_NOT_FOUND",
        message: "The requested transcript does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSegments("transcript-1"), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("TRANSCRIPT_NOT_FOUND");
  });
});

describe("useTranscriptSpeakers", () => {
  it("fetches a transcript's speakers through the service layer", async () => {
    getTranscriptSpeakersMock.mockResolvedValue([speaker]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSpeakers("transcript-1"), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([speaker]);
    expect(getTranscriptSpeakersMock).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when transcriptId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSpeakers(null), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getTranscriptSpeakersMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    getTranscriptSpeakersMock.mockRejectedValue(
      new ApiError({
        code: "TRANSCRIPT_NOT_FOUND",
        message: "The requested transcript does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptSpeakers("transcript-1"), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("TRANSCRIPT_NOT_FOUND");
  });
});

describe("useTranscriptTranslations", () => {
  it("fetches a transcript's translations through the service layer", async () => {
    getTranscriptTranslationsMock.mockResolvedValue([translation]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(
      () => useTranscriptTranslations("transcript-1"),
      { wrapper },
    );

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([translation]);
    expect(getTranscriptTranslationsMock).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when transcriptId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptTranslations(null), {
      wrapper,
    });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getTranscriptTranslationsMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    getTranscriptTranslationsMock.mockRejectedValue(
      new ApiError({
        code: "TRANSCRIPT_NOT_FOUND",
        message: "The requested transcript does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(
      () => useTranscriptTranslations("transcript-1"),
      { wrapper },
    );

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("TRANSCRIPT_NOT_FOUND");
  });
});

describe("useTranscriptTtsOutputs", () => {
  it("fetches a transcript's TTS outputs through the service layer", async () => {
    getTranscriptTtsOutputsMock.mockResolvedValue([ttsOutput]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(
      () => useTranscriptTtsOutputs("transcript-1"),
      { wrapper },
    );

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([ttsOutput]);
    expect(getTranscriptTtsOutputsMock).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when transcriptId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTranscriptTtsOutputs(null), {
      wrapper,
    });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getTranscriptTtsOutputsMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    getTranscriptTtsOutputsMock.mockRejectedValue(
      new ApiError({
        code: "TRANSCRIPT_NOT_FOUND",
        message: "The requested transcript does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(
      () => useTranscriptTtsOutputs("transcript-1"),
      { wrapper },
    );

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("TRANSCRIPT_NOT_FOUND");
  });
});

describe("query key helpers", () => {
  it("transcriptsQueryKey scopes the key to the video id", () => {
    expect(transcriptsQueryKey("video-1")).toEqual([
      ...TRANSCRIPTS_QUERY_KEY_PREFIX,
      "video-1",
    ]);
  });

  it("transcriptSegmentsQueryKey scopes the key to the transcript id", () => {
    expect(transcriptSegmentsQueryKey("transcript-1")).toEqual([
      ...TRANSCRIPTS_QUERY_KEY_PREFIX,
      "transcript-1",
      "segments",
    ]);
  });

  it("transcriptSpeakersQueryKey scopes the key to the transcript id", () => {
    expect(transcriptSpeakersQueryKey("transcript-1")).toEqual([
      ...TRANSCRIPTS_QUERY_KEY_PREFIX,
      "transcript-1",
      "speakers",
    ]);
  });

  it("transcriptTranslationsQueryKey scopes the key to the transcript id", () => {
    expect(transcriptTranslationsQueryKey("transcript-1")).toEqual([
      ...TRANSCRIPTS_QUERY_KEY_PREFIX,
      "transcript-1",
      "translations",
    ]);
  });

  it("transcriptTtsOutputsQueryKey scopes the key to the transcript id", () => {
    expect(transcriptTtsOutputsQueryKey("transcript-1")).toEqual([
      ...TRANSCRIPTS_QUERY_KEY_PREFIX,
      "transcript-1",
      "tts-outputs",
    ]);
  });
});

describe("useUpdateTranslation", () => {
  it("patches through the service and invalidates translations", async () => {
    updateTranslationMock.mockResolvedValue({
      ...translation,
      translatedText: "ការបកប្រែថ្មី",
    });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({
      translationId: translation.id,
      translatedText: "ការបកប្រែថ្មី",
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
      translation.id,
      { translatedText: "ការបកប្រែថ្មី" },
    );
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTranslationsQueryKey(transcript.id),
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTtsOutputsQueryKey(transcript.id),
    });
  });

  it("does not invalidate TTS outputs when only reviewed changes", async () => {
    updateTranslationMock.mockResolvedValue({ ...translation, reviewed: true });
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({ translationId: translation.id, reviewed: true });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: transcriptTranslationsQueryKey(transcript.id),
    });
    expect(invalidateSpy).not.toHaveBeenCalledWith({
      queryKey: transcriptTtsOutputsQueryKey(transcript.id),
    });
  });

  it("surfaces a service failure as the mutation's error state", async () => {
    updateTranslationMock.mockRejectedValue(
      new ApiError({
        code: "TRANSLATION_NOT_FOUND",
        message: "The requested translation does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useUpdateTranslation(transcript.id), {
      wrapper,
    });
    result.current.mutate({ translationId: translation.id, reviewed: true });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect(result.current.error).toBeInstanceOf(ApiError);
  });
});
