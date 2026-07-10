/**
 * Video import/library data-plane service tests (handbook part 20,
 * /videos; ADR-0009). Covers both REST transports — the IPC data
 * proxies used inside Electron and the HTTP fallback for plain-browser
 * development — wire-format mapping (snake_case payloads, camelCase
 * results), error mapping onto structured ApiError codes, and
 * `importVideoFolder`'s shell-command path (Electron-only, no REST
 * fallback).
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  deleteVideoRecord,
  exportVideo,
  getVideoAssets,
  getVideoRecord,
  importVideoFolder,
  importVideos,
  listVideoRecords,
} from "@/services/video-service";
import type { VideoExportRequest } from "@/types/export";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireVideo = {
  id: "11111111-1111-4111-8111-111111111111",
  project_id: "22222222-2222-4222-8222-222222222222",
  filename: "clip.mp4",
  width: 1920,
  height: 1080,
  fps: 29.97,
  duration_ms: 61234,
  video_codec: "h264",
  audio_codec: "aac",
  checksum: "deadbeef",
  job_id: "33333333-3333-4333-8333-333333333333",
};

const camelVideo = {
  id: wireVideo.id,
  projectId: wireVideo.project_id,
  filename: "clip.mp4",
  width: 1920,
  height: 1080,
  fps: 29.97,
  durationMs: 61234,
  videoCodec: "h264",
  audioCodec: "aac",
  checksum: "deadbeef",
  jobId: wireVideo.job_id,
};

const wireImportResponse = {
  imported: [wireVideo],
  skipped: [
    { path: "/videos/bad.mp4", code: "INVALID_MEDIA", message: "Corrupt file" },
  ],
};

const camelImportResponse = {
  imported: [camelVideo],
  skipped: [
    { path: "/videos/bad.mp4", code: "INVALID_MEDIA", message: "Corrupt file" },
  ],
};

const notFoundEnvelope = {
  success: false,
  error: {
    code: "VIDEO_NOT_FOUND",
    message: "The requested video does not exist.",
    recoverable: true,
  },
};

function envelope(data: unknown): unknown {
  return { success: true, data, meta: {} };
}

function ipcOk(
  payload: unknown,
  init: { status?: number; requestId?: string } = {},
): IpcResult<BackendHttpResponse> {
  return {
    ok: true,
    data: {
      status: init.status ?? 200,
      requestId: init.requestId ?? "req-ipc",
      payload,
    },
  };
}

function stubIpcApi(overrides: Partial<KhmerDubApi>): Partial<KhmerDubApi> {
  vi.stubGlobal("khmerdub", overrides);
  return overrides;
}

function jsonResponse(body: unknown, init: { status?: number } = {}): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: new Headers({ "Content-Type": "application/json" }),
  });
}

function stubFetch(implementation: typeof fetch): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(implementation);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function captureRejection(promise: Promise<unknown>): Promise<ApiError> {
  const outcome = await promise.then(
    () => undefined,
    (cause: unknown) => cause,
  );
  expect(outcome).toBeInstanceOf(ApiError);
  return outcome as ApiError;
}

beforeEach(() => {
  vi.spyOn(console, "debug").mockImplementation(() => undefined);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("IPC transport (preload API present)", () => {
  it("lists a project's videos and maps to camelCase", async () => {
    const api = stubIpcApi({
      listVideos: vi.fn().mockResolvedValue(ipcOk(envelope([wireVideo]))),
    });

    const videos = await listVideoRecords(wireVideo.project_id);

    expect(videos).toEqual([camelVideo]);
    expect(api.listVideos).toHaveBeenCalledExactlyOnceWith(
      wireVideo.project_id,
    );
  });

  it("fetches a single video through video:get", async () => {
    const api = stubIpcApi({
      getVideo: vi.fn().mockResolvedValue(ipcOk(envelope(wireVideo))),
    });

    const video = await getVideoRecord(wireVideo.id);

    expect(video).toEqual(camelVideo);
    expect(api.getVideo).toHaveBeenCalledExactlyOnceWith(wireVideo.id);
  });

  it("fetches a video's assets through video:get-assets and maps to camelCase", async () => {
    const wireAssets = [
      { id: "asset-1", asset_type: "thumbnail", content_base64: "dGh1bWI=" },
      { id: "asset-2", asset_type: "waveform", content_base64: "eyJwZWFrcyI6W119" },
    ];
    const api = stubIpcApi({
      getVideoAssets: vi.fn().mockResolvedValue(ipcOk(envelope(wireAssets))),
    });

    const assets = await getVideoAssets(wireVideo.id);

    expect(assets).toEqual([
      { id: "asset-1", assetType: "thumbnail", contentBase64: "dGh1bWI=" },
      { id: "asset-2", assetType: "waveform", contentBase64: "eyJwZWFrcyI6W119" },
    ]);
    expect(api.getVideoAssets).toHaveBeenCalledExactlyOnceWith(wireVideo.id);
  });

  it("returns an empty list when a video has no assets yet", async () => {
    const api = stubIpcApi({
      getVideoAssets: vi.fn().mockResolvedValue(ipcOk(envelope([]))),
    });

    await expect(getVideoAssets(wireVideo.id)).resolves.toEqual([]);
    expect(api.getVideoAssets).toHaveBeenCalledExactlyOnceWith(wireVideo.id);
  });

  it("deletes a video through video:delete and returns null", async () => {
    const api = stubIpcApi({
      deleteVideo: vi.fn().mockResolvedValue(ipcOk(envelope(null))),
    });

    await expect(deleteVideoRecord(wireVideo.id)).resolves.toBeNull();
    expect(api.deleteVideo).toHaveBeenCalledExactlyOnceWith(wireVideo.id);
  });

  it("submits a batch import through video:import and maps imported/skipped", async () => {
    const api = stubIpcApi({
      importVideos: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireImportResponse))),
    });

    const result = await importVideos(wireVideo.project_id, [
      "/videos/clip.mp4",
    ]);

    expect(result).toEqual(camelImportResponse);
    expect(api.importVideos).toHaveBeenCalledExactlyOnceWith({
      project_id: wireVideo.project_id,
      paths: ["/videos/clip.mp4"],
    });
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubIpcApi({
      getVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getVideoRecord("missing"));

    expect(error.code).toBe("VIDEO_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      listVideos: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([{ ...wireVideo, width: "wide" }]))),
    });

    const error = await captureRejection(listVideoRecords(wireVideo.project_id));

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists videos from GET /api/v1/videos?project_id=", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireVideo]))),
    );

    const videos = await listVideoRecords(wireVideo.project_id);

    expect(videos).toEqual([camelVideo]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/videos?project_id=${wireVideo.project_id}`,
    );
    expect(init.method).toBe("GET");
  });

  it("imports videos with a JSON POST body", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireImportResponse))),
    );

    const result = await importVideos(wireVideo.project_id, [
      "/videos/clip.mp4",
    ]);

    expect(result).toEqual(camelImportResponse);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/videos/import");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      project_id: wireVideo.project_id,
      paths: ["/videos/clip.mp4"],
    });
  });

  it("fetches a video's assets from GET /api/v1/videos/{id}/assets", async () => {
    const wireAssets = [
      { id: "asset-1", asset_type: "thumbnail", content_base64: "dGh1bWI=" },
    ];
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireAssets))),
    );

    const assets = await getVideoAssets(wireVideo.id);

    expect(assets).toEqual([
      { id: "asset-1", assetType: "thumbnail", contentBase64: "dGh1bWI=" },
    ]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/videos/${wireVideo.id}/assets`,
    );
    expect(init.method).toBe("GET");
  });

  it("deletes a video via DELETE /api/v1/videos/{id}", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(null))),
    );

    await expect(deleteVideoRecord(wireVideo.id)).resolves.toBeNull();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`http://127.0.0.1:8000/api/v1/videos/${wireVideo.id}`);
    expect(init.method).toBe("DELETE");
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(listVideoRecords(wireVideo.project_id));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});

describe("exportVideo (ADR-0018 user export)", () => {
  const exportRequest: VideoExportRequest = {
    destinationPath: "/exports/out",
    artifacts: ["mp4", "srt"],
    subtitleMode: "khmer",
  };

  const wireExportBody = {
    destination_path: "/exports/out",
    artifacts: ["mp4", "srt"],
    subtitle_mode: "khmer",
  };

  const wireExportResponse = {
    artifacts: [
      {
        artifact: "mp4",
        success: true,
        filename: "clip.mp4",
        overwritten: false,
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

  const notReadyEnvelope = {
    success: false,
    error: {
      code: "EXPORT_NOT_READY",
      message: "The video has no completed render to export yet.",
      recoverable: true,
    },
  };

  const destinationInvalidEnvelope = {
    success: false,
    error: {
      code: "EXPORT_DESTINATION_INVALID",
      message: "The export destination was rejected: not a directory.",
      recoverable: true,
    },
  };

  it("exports over IPC, mapping the camelCase request to the wire body", async () => {
    const api = stubIpcApi({
      exportVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireExportResponse))),
    });

    const result = await exportVideo(wireVideo.id, exportRequest);

    expect(result).toEqual(wireExportResponse);
    expect(api.exportVideo).toHaveBeenCalledExactlyOnceWith(
      wireVideo.id,
      wireExportBody,
    );
  });

  it("reports per-artifact partial success without throwing (ADR-0009 posture)", async () => {
    stubIpcApi({
      exportVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireExportResponse))),
    });

    const result = await exportVideo(wireVideo.id, exportRequest);

    expect(result.artifacts[1]?.success).toBe(false);
    expect(result.artifacts[1]?.reason).toBe(
      "No subtitle assets exist for this video yet.",
    );
  });

  it("maps the 409 EXPORT_NOT_READY envelope onto ApiError", async () => {
    stubIpcApi({
      exportVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(notReadyEnvelope, { status: 409 })),
    });

    const error = await captureRejection(
      exportVideo(wireVideo.id, exportRequest),
    );

    expect(error.code).toBe("EXPORT_NOT_READY");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(409);
  });

  it("maps the 422 EXPORT_DESTINATION_INVALID envelope onto ApiError", async () => {
    stubIpcApi({
      exportVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(destinationInvalidEnvelope, { status: 422 })),
    });

    const error = await captureRejection(
      exportVideo(wireVideo.id, exportRequest),
    );

    expect(error.code).toBe("EXPORT_DESTINATION_INVALID");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(422);
  });

  it("rejects a response that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      exportVideo: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope({ artifacts: [{ artifact: 7 }] }))),
    });

    const error = await captureRejection(
      exportVideo(wireVideo.id, exportRequest),
    );

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("falls back to POST /api/v1/videos/{id}/export over HTTP with the wire body", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireExportResponse))),
    );

    const result = await exportVideo(wireVideo.id, exportRequest);

    expect(result).toEqual(wireExportResponse);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/videos/${wireVideo.id}/export`,
    );
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual(wireExportBody);
  });

  it("maps the 409 envelope onto ApiError on the HTTP fallback too", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse(notReadyEnvelope, { status: 409 })),
    );

    const error = await captureRejection(
      exportVideo(wireVideo.id, exportRequest),
    );

    expect(error.code).toBe("EXPORT_NOT_READY");
    expect(error.status).toBe(409);
  });
});

describe("importVideoFolder (shell command, Electron-only)", () => {
  it("walks a directory through video:import-folder and validates the response", async () => {
    const api = stubIpcApi({
      importVideoFolder: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireImportResponse))),
    });

    const result = await importVideoFolder(
      wireVideo.project_id,
      "/videos/incoming",
    );

    expect(result).toEqual(camelImportResponse);
    expect(api.importVideoFolder).toHaveBeenCalledExactlyOnceWith({
      project_id: wireVideo.project_id,
      directory: "/videos/incoming",
    });
  });

  it("maps a structured IpcError result onto ApiError", async () => {
    stubIpcApi({
      importVideoFolder: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "NO_VIDEOS_FOUND",
          message: "The folder contains no supported video files.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(
      importVideoFolder(wireVideo.project_id, "/videos/empty"),
    );

    expect(error.code).toBe("NO_VIDEOS_FOUND");
  });

  it("throws IPC_CHANNEL_MISSING outside Electron (no browser equivalent)", async () => {
    const error = await captureRejection(
      importVideoFolder(wireVideo.project_id, "/videos/incoming"),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(error.recoverable).toBe(false);
  });

  it("rejects immediately when the signal is already aborted", async () => {
    const controller = new AbortController();
    controller.abort();

    await expect(
      importVideoFolder(
        wireVideo.project_id,
        "/videos/incoming",
        controller.signal,
      ),
    ).rejects.toThrow();
  });
});
