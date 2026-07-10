/**
 * Video library state hook tests (ADR-0006: jsdom + React Testing
 * Library). Covers the part 06 state split (the per-project video list is
 * TanStack Query server state) and the three import/delete mutations,
 * which invalidate the whole video-list query family on success —
 * mirroring `use-queue.ts`'s broad `invalidateQueueQueries`.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { PROJECT_THUMBNAILS_QUERY_KEY_PREFIX } from "@/hooks/use-projects";
import {
  VIDEOS_QUERY_KEY_PREFIX,
  useDeleteVideo,
  useExportVideo,
  useImportVideoFolder,
  useImportVideos,
  useVideoAssets,
  useVideoWaveform,
  useVideos,
  videoAssetsQueryKey,
  videosQueryKey,
} from "@/hooks/use-videos";
import { ApiError } from "@/services/api-error";
import {
  deleteVideoRecord,
  exportVideo,
  getVideoAssets,
  importVideoFolder,
  importVideos,
  listVideoRecords,
} from "@/services/video-service";
import type { VideoExportResponse } from "@/types/export";
import type { Video, VideoAsset, VideoImportResponse } from "@/types/video";

vi.mock("@/services/video-service", () => ({
  deleteVideoRecord: vi.fn(),
  exportVideo: vi.fn(),
  getVideoAssets: vi.fn(),
  importVideoFolder: vi.fn(),
  importVideos: vi.fn(),
  listVideoRecords: vi.fn(),
}));

const listVideoRecordsMock = vi.mocked(listVideoRecords);
const importVideosMock = vi.mocked(importVideos);
const importVideoFolderMock = vi.mocked(importVideoFolder);
const deleteVideoRecordMock = vi.mocked(deleteVideoRecord);
const getVideoAssetsMock = vi.mocked(getVideoAssets);
const exportVideoMock = vi.mocked(exportVideo);

const video: Video = {
  id: "video-1",
  projectId: "proj-1",
  filename: "clip.mp4",
  width: 1920,
  height: 1080,
  fps: 30,
  durationMs: 5000,
  videoCodec: "h264",
  audioCodec: "aac",
  checksum: "checksum-1",
  jobId: "job-1",
};

const videoAsset: VideoAsset = {
  id: "asset-1",
  assetType: "thumbnail",
  contentBase64: "dGh1bWI=",
};

const importResult: VideoImportResponse = {
  imported: [video],
  skipped: [],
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

describe("useVideos", () => {
  it("fetches a project's video list through the service layer", async () => {
    listVideoRecordsMock.mockResolvedValue([video]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useVideos("proj-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([video]);
    expect(listVideoRecordsMock).toHaveBeenCalledExactlyOnceWith(
      "proj-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when there is no active project id", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useVideos(null), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(listVideoRecordsMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    listVideoRecordsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useVideos("proj-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("useVideoAssets", () => {
  it("fetches a video's assets through the service layer", async () => {
    getVideoAssetsMock.mockResolvedValue([videoAsset]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useVideoAssets("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([videoAsset]);
    expect(getVideoAssetsMock).toHaveBeenCalledExactlyOnceWith(
      "video-1",
      expect.any(AbortSignal),
    );
  });

  it("surfaces structured ApiError failures", async () => {
    getVideoAssetsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useVideoAssets("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("videoAssetsQueryKey", () => {
  it("scopes the query key to the video id", () => {
    expect(videoAssetsQueryKey("video-1")).toEqual([
      ...VIDEOS_QUERY_KEY_PREFIX,
      "video-1",
      "assets",
    ]);
  });
});

describe("video import/delete mutations", () => {
  it("useImportVideos submits a batch and invalidates the video list cache", async () => {
    importVideosMock.mockResolvedValue(importResult);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useImportVideos(), { wrapper });
    result.current.mutate({ projectId: "proj-1", paths: ["/videos/clip.mp4"] });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(importVideosMock).toHaveBeenCalledExactlyOnceWith("proj-1", [
      "/videos/clip.mp4",
    ]);
    expect(result.current.data).toEqual(importResult);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: VIDEOS_QUERY_KEY_PREFIX,
    });
    // Importing writes projects.thumbnail_path (Phase 17 WP-3; ADR-0017).
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
    });
  });

  it("useImportVideoFolder walks a directory and invalidates the cache", async () => {
    importVideoFolderMock.mockResolvedValue(importResult);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useImportVideoFolder(), { wrapper });
    result.current.mutate({ projectId: "proj-1", directory: "/videos/incoming" });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(importVideoFolderMock).toHaveBeenCalledExactlyOnceWith(
      "proj-1",
      "/videos/incoming",
    );
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: VIDEOS_QUERY_KEY_PREFIX,
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
    });
  });

  it("useDeleteVideo deletes a video and invalidates the cache", async () => {
    deleteVideoRecordMock.mockResolvedValue(null);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useDeleteVideo(), { wrapper });
    result.current.mutate(video.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(deleteVideoRecordMock).toHaveBeenCalledExactlyOnceWith(video.id);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: VIDEOS_QUERY_KEY_PREFIX,
    });
    // Deleting recomputes projects.thumbnail_path (Phase 17 WP-3; ADR-0017).
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: PROJECT_THUMBNAILS_QUERY_KEY_PREFIX,
    });
  });

  it("surfaces a mutation ApiError failure", async () => {
    importVideosMock.mockRejectedValue(
      new ApiError({
        code: "PROJECT_NOT_FOUND",
        message: "The requested project does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useImportVideos(), { wrapper });
    result.current.mutate({ projectId: "missing", paths: ["/videos/clip.mp4"] });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("PROJECT_NOT_FOUND");
  });
});

describe("useExportVideo (ADR-0018)", () => {
  const exportRequest = {
    destinationPath: "/exports/out",
    artifacts: ["mp4", "srt"],
    subtitleMode: "khmer",
  } as const;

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

  it("exports through the service layer and returns the per-artifact results", async () => {
    exportVideoMock.mockResolvedValue(exportResponse);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useExportVideo(), { wrapper });
    result.current.mutate({ videoId: video.id, request: exportRequest });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(exportVideoMock).toHaveBeenCalledExactlyOnceWith(
      video.id,
      exportRequest,
    );
    expect(result.current.data).toEqual(exportResponse);
  });

  it("does not invalidate any query cache (exported files leave the app's management)", async () => {
    exportVideoMock.mockResolvedValue(exportResponse);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useExportVideo(), { wrapper });
    result.current.mutate({ videoId: video.id, request: exportRequest });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  it("surfaces a request-level ApiError failure (EXPORT_NOT_READY)", async () => {
    exportVideoMock.mockRejectedValue(
      new ApiError({
        code: "EXPORT_NOT_READY",
        message: "The video has no completed render to export yet.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useExportVideo(), { wrapper });
    result.current.mutate({ videoId: video.id, request: exportRequest });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("EXPORT_NOT_READY");
  });
});

describe("videosQueryKey", () => {
  it("scopes the query key to the project id", () => {
    expect(videosQueryKey("proj-1")).toEqual([...VIDEOS_QUERY_KEY_PREFIX, "proj-1"]);
  });
});

describe("useVideoWaveform", () => {
  const waveformPeaks = { sampleRate: 16_000, durationMs: 2_000, peaks: [[-10, 10], [-5, 5]] };
  const waveformAsset: VideoAsset = {
    id: "asset-1",
    assetType: "waveform",
    contentBase64: btoa(JSON.stringify(waveformPeaks)),
  };
  const thumbnailAsset: VideoAsset = {
    id: "asset-2",
    assetType: "thumbnail",
    contentBase64: "irrelevant",
  };

  it("parses the waveform asset's base64 JSON payload", async () => {
    getVideoAssetsMock.mockResolvedValue([thumbnailAsset, waveformAsset]);
    const { wrapper } = createWrapper();
    const { result } = renderHook(() => useVideoWaveform("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(waveformPeaks);
  });

  it("resolves to undefined data when no waveform asset exists yet", async () => {
    getVideoAssetsMock.mockResolvedValue([thumbnailAsset]);
    const { wrapper } = createWrapper();
    const { result } = renderHook(() => useVideoWaveform("video-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toBeUndefined();
  });
});
