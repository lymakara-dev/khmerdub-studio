/**
 * Renderer IPC client tests (handbook part 06, IPC Layer; part 12,
 * Testing). Covers transport detection (`getIpcApi`), the path → proxy
 * channel routing, the IPC_CHANNEL_MISSING guard against silent HTTP
 * fallback, mapping of structured IpcError results onto ApiError, and
 * caller cancellation (REQUEST_ABORTED).
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import { getIpcApi, ipcGet, ipcRequest } from "@/services/ipc-client";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

function okResult(
  payload: unknown = { success: true, data: {}, meta: {} },
): IpcResult<BackendHttpResponse> {
  return { ok: true, data: { status: 200, requestId: "req-1", payload } };
}

function createApi(overrides: Partial<KhmerDubApi> = {}): KhmerDubApi {
  return {
    getBackendStatus: vi.fn(),
    getHealth: vi.fn().mockResolvedValue(okResult()),
    getSystem: vi.fn().mockResolvedValue(okResult()),
    getSystemMetrics: vi.fn().mockResolvedValue(okResult()),
    listProjectRecords: vi.fn().mockResolvedValue(okResult()),
    createProjectRecord: vi.fn().mockResolvedValue(okResult()),
    getProjectRecord: vi.fn().mockResolvedValue(okResult()),
    updateProjectRecord: vi.fn().mockResolvedValue(okResult()),
    deleteProjectRecord: vi.fn().mockResolvedValue(okResult()),
    getProjectThumbnail: vi.fn().mockResolvedValue(okResult()),
    createProject: vi.fn().mockResolvedValue(okResult()),
    openProject: vi.fn().mockResolvedValue(okResult()),
    saveProject: vi.fn().mockResolvedValue(okResult()),
    closeProject: vi.fn(),
    startJob: vi.fn().mockResolvedValue(okResult()),
    pauseJob: vi.fn().mockResolvedValue(okResult()),
    resumeJob: vi.fn().mockResolvedValue(okResult()),
    cancelJob: vi.fn().mockResolvedValue(okResult()),
    retryJob: vi.fn().mockResolvedValue(okResult()),
    listJobRecords: vi.fn().mockResolvedValue(okResult()),
    getJobRecord: vi.fn().mockResolvedValue(okResult()),
    getJobLogs: vi.fn().mockResolvedValue(okResult()),
    getJobStages: vi.fn().mockResolvedValue(okResult()),
    getJobRenderJobs: vi.fn().mockResolvedValue(okResult()),
    getQueueStatus: vi.fn().mockResolvedValue(okResult()),
    importVideos: vi.fn().mockResolvedValue(okResult()),
    importVideoFolder: vi.fn().mockResolvedValue(okResult()),
    listVideos: vi.fn().mockResolvedValue(okResult()),
    getVideo: vi.fn().mockResolvedValue(okResult()),
    deleteVideo: vi.fn().mockResolvedValue(okResult()),
    getVideoAssets: vi.fn().mockResolvedValue(okResult()),
    exportVideo: vi.fn().mockResolvedValue(okResult()),
    listTranscripts: vi.fn().mockResolvedValue(okResult()),
    getTranscript: vi.fn().mockResolvedValue(okResult()),
    getTranscriptSegments: vi.fn().mockResolvedValue(okResult()),
    getTranscriptSpeakers: vi.fn().mockResolvedValue(okResult()),
    getTranscriptTranslations: vi.fn().mockResolvedValue(okResult()),
    getTranscriptTtsOutputs: vi.fn().mockResolvedValue(okResult()),
    updateTranslation: vi.fn().mockResolvedValue(okResult()),
    getSettings: vi.fn().mockResolvedValue(okResult()),
    updateSettings: vi.fn().mockResolvedValue(okResult()),
    listProviders: vi.fn().mockResolvedValue(okResult()),
    getProviderHealth: vi.fn().mockResolvedValue(okResult()),
    testProvider: vi.fn().mockResolvedValue(okResult()),
    resolveDroppedFiles: vi.fn().mockReturnValue([]),
    showOpenProjectDialog: vi.fn(),
    showSaveProjectDialog: vi.fn(),
    showImportVideosDialog: vi.fn(),
    showExportFolderDialog: vi.fn(),
    showImportFolderDialog: vi.fn(),
    onBackendConnected: vi.fn(),
    onBackendDisconnected: vi.fn(),
    onQueueUpdated: vi.fn(),
    onJobCreated: vi.fn(),
    onJobStarted: vi.fn(),
    onJobCompleted: vi.fn(),
    onJobFailed: vi.fn(),
    onStageStarted: vi.fn(),
    onStageCompleted: vi.fn(),
    onProgressUpdated: vi.fn(),
    onRenderCompleted: vi.fn(),
    ...overrides,
  };
}

/** Resolve with the rejection reason of `promise` (which must reject). */
async function captureRejection(promise: Promise<unknown>): Promise<ApiError> {
  const outcome = await promise.then(
    () => undefined,
    (cause: unknown) => cause,
  );
  expect(outcome).toBeInstanceOf(ApiError);
  return outcome as ApiError;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("getIpcApi", () => {
  it("returns undefined outside Electron (no preload API)", () => {
    expect(getIpcApi()).toBeUndefined();
  });

  it("returns the preload API when window.khmerdub is exposed", () => {
    const api = createApi();
    vi.stubGlobal("khmerdub", api);
    expect(getIpcApi()).toBe(api);
  });
});

describe("ipcGet routing", () => {
  it("routes GET /health to the backend:get-health proxy", async () => {
    const api = createApi();
    const response = await ipcGet(api, "/health");

    expect(api.getHealth).toHaveBeenCalledOnce();
    expect(api.getSystem).not.toHaveBeenCalled();
    expect(response.status).toBe(200);
    expect(response.requestId).toBe("req-1");
  });

  it("routes GET /system to the backend:get-system proxy", async () => {
    const api = createApi();
    await ipcGet(api, "/system");

    expect(api.getSystem).toHaveBeenCalledOnce();
    expect(api.getHealth).not.toHaveBeenCalled();
  });

  it("routes GET /system/metrics to the backend:get-system-metrics proxy", async () => {
    const api = createApi();
    await ipcGet(api, "/system/metrics");

    expect(api.getSystemMetrics).toHaveBeenCalledOnce();
    expect(api.getSystem).not.toHaveBeenCalled();
  });

  it("returns the raw proxied response untouched", async () => {
    const payload = { success: true, data: { status: "ok" }, meta: {} };
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue(okResult(payload)),
    });

    const response = await ipcGet(api, "/health");

    expect(response).toEqual({ status: 200, requestId: "req-1", payload });
  });

  it("fails loudly with IPC_CHANNEL_MISSING for a path without a proxy channel", async () => {
    const api = createApi();

    const error = await captureRejection(ipcGet(api, "/unknown"));

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(error.recoverable).toBe(false);
    expect(api.getHealth).not.toHaveBeenCalled();
    expect(api.getSystem).not.toHaveBeenCalled();
  });
});

describe("ipcRequest project data-proxy routing", () => {
  it("routes GET /projects to the backend:list-projects proxy", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/projects" });

    expect(api.listProjectRecords).toHaveBeenCalledOnce();
    expect(api.getProjectRecord).not.toHaveBeenCalled();
  });

  it("routes POST /projects with the wire body to backend:create-project", async () => {
    const api = createApi();
    const body = { name: "Demo", root_path: "/media/demo" };

    await ipcRequest(api, { method: "POST", path: "/projects", body });

    expect(api.createProjectRecord).toHaveBeenCalledExactlyOnceWith(body);
  });

  it("routes GET /projects/{id} to backend:get-project with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/projects/proj-1" });

    expect(api.getProjectRecord).toHaveBeenCalledExactlyOnceWith("proj-1");
    expect(api.listProjectRecords).not.toHaveBeenCalled();
  });

  it("routes PATCH /projects/{id} with id and body to backend:update-project", async () => {
    const api = createApi();
    const body = { name: "Renamed", mark_opened: true };

    await ipcRequest(api, {
      method: "PATCH",
      path: "/projects/proj-2",
      body,
    });

    expect(api.updateProjectRecord).toHaveBeenCalledExactlyOnceWith(
      "proj-2",
      body,
    );
  });

  it("routes PATCH /transcripts/translations/{id} with id and body to transcript:update-translation", async () => {
    const api = createApi();
    const body = { translated_text: "ការបកប្រែថ្មី" };

    await ipcRequest(api, {
      method: "PATCH",
      path: "/transcripts/translations/translation-1",
      body,
    });

    expect(api.updateTranslation).toHaveBeenCalledExactlyOnceWith(
      "translation-1",
      body,
    );
  });

  it("routes GET /projects/{id}/thumbnail to backend:get-project-thumbnail (ADR-0017)", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/projects/proj-1/thumbnail" });

    expect(api.getProjectThumbnail).toHaveBeenCalledExactlyOnceWith("proj-1");
    expect(api.getProjectRecord).not.toHaveBeenCalled();
  });

  it("routes DELETE /projects/{id} to backend:delete-project", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "DELETE", path: "/projects/proj-3" });

    expect(api.deleteProjectRecord).toHaveBeenCalledExactlyOnceWith("proj-3");
  });

  it("rejects a method without a proxy channel with IPC_CHANNEL_MISSING", async () => {
    const api = createApi();

    const error = await captureRejection(
      ipcRequest(api, { method: "POST", path: "/health" }),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(api.getHealth).not.toHaveBeenCalled();
  });

  it("does not match an id route against a trailing empty segment", async () => {
    const api = createApi();

    const error = await captureRejection(
      ipcRequest(api, { method: "GET", path: "/projects/" }),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(api.getProjectRecord).not.toHaveBeenCalled();
  });
});

describe("ipcRequest job / queue-status data-proxy routing", () => {
  it("routes GET /jobs to the backend:list-jobs proxy with no filter", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs" });

    expect(api.listJobRecords).toHaveBeenCalledExactlyOnceWith(undefined);
  });

  it("routes GET /jobs?status=running to backend:list-jobs with the parsed filter", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs?status=running" });

    expect(api.listJobRecords).toHaveBeenCalledExactlyOnceWith("running");
  });

  it("routes GET /jobs/{id} to backend:get-job with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs/job-1" });

    expect(api.getJobRecord).toHaveBeenCalledExactlyOnceWith("job-1");
    expect(api.listJobRecords).not.toHaveBeenCalled();
  });

  it("routes GET /jobs/{id}/logs to backend:get-job-logs", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs/job-1/logs" });

    expect(api.getJobLogs).toHaveBeenCalledExactlyOnceWith("job-1");
  });

  it("routes GET /jobs/{id}/stages to backend:get-job-stages", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs/job-1/stages" });

    expect(api.getJobStages).toHaveBeenCalledExactlyOnceWith("job-1");
  });

  it("routes GET /jobs/{id}/render-jobs to backend:get-job-render-jobs (ADR-0016)", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/jobs/job-1/render-jobs" });

    expect(api.getJobRenderJobs).toHaveBeenCalledExactlyOnceWith("job-1");
    expect(api.getJobRecord).not.toHaveBeenCalled();
  });

  it("routes GET /queue/status to backend:get-queue-status", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/queue/status" });

    expect(api.getQueueStatus).toHaveBeenCalledOnce();
  });

  it("routes POST /queue/start with the job id unwrapped from the body", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "POST",
      path: "/queue/start",
      body: { job_id: "job-1" },
    });

    expect(api.startJob).toHaveBeenCalledExactlyOnceWith("job-1");
  });

  it("routes POST /queue/pause, /resume, /cancel, /retry to their commands", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "POST",
      path: "/queue/pause",
      body: { job_id: "job-1" },
    });
    await ipcRequest(api, {
      method: "POST",
      path: "/queue/resume",
      body: { job_id: "job-1" },
    });
    await ipcRequest(api, {
      method: "POST",
      path: "/queue/cancel",
      body: { job_id: "job-1" },
    });
    await ipcRequest(api, {
      method: "POST",
      path: "/queue/retry",
      body: { job_id: "job-1" },
    });

    expect(api.pauseJob).toHaveBeenCalledExactlyOnceWith("job-1");
    expect(api.resumeJob).toHaveBeenCalledExactlyOnceWith("job-1");
    expect(api.cancelJob).toHaveBeenCalledExactlyOnceWith("job-1");
    expect(api.retryJob).toHaveBeenCalledExactlyOnceWith("job-1");
  });

  it("does not match a jobs id route against a trailing empty segment", async () => {
    const api = createApi();

    const error = await captureRejection(
      ipcRequest(api, { method: "GET", path: "/jobs/" }),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(api.getJobRecord).not.toHaveBeenCalled();
  });
});

describe("ipcRequest video data-proxy routing", () => {
  it("routes GET /videos?project_id= to video:list with the parsed id", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/videos?project_id=proj-1" });

    expect(api.listVideos).toHaveBeenCalledExactlyOnceWith("proj-1");
  });

  it("routes GET /videos with no project_id to video:list with an empty string", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/videos" });

    expect(api.listVideos).toHaveBeenCalledExactlyOnceWith("");
  });

  it("routes POST /videos/import with the wire body to video:import", async () => {
    const api = createApi();
    const body = { project_id: "proj-1", paths: ["/videos/clip.mp4"] };

    await ipcRequest(api, { method: "POST", path: "/videos/import", body });

    expect(api.importVideos).toHaveBeenCalledExactlyOnceWith(body);
  });

  it("routes GET /videos/{id} to video:get with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/videos/video-1" });

    expect(api.getVideo).toHaveBeenCalledExactlyOnceWith("video-1");
    expect(api.listVideos).not.toHaveBeenCalled();
  });

  it("routes DELETE /videos/{id} to video:delete", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "DELETE", path: "/videos/video-2" });

    expect(api.deleteVideo).toHaveBeenCalledExactlyOnceWith("video-2");
  });

  it("routes GET /videos/{id}/assets to video:get-assets with the captured id (ADR-0010)", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/videos/video-1/assets" });

    expect(api.getVideoAssets).toHaveBeenCalledExactlyOnceWith("video-1");
    expect(api.getVideo).not.toHaveBeenCalled();
  });

  it("routes POST /videos/{id}/export with id and body to backend:export-video (ADR-0018)", async () => {
    const api = createApi();
    const body = {
      destination_path: "/exports/out",
      artifacts: ["mp4", "srt"],
      subtitle_mode: "khmer",
    };

    await ipcRequest(api, {
      method: "POST",
      path: "/videos/video-1/export",
      body,
    });

    expect(api.exportVideo).toHaveBeenCalledExactlyOnceWith("video-1", body);
    expect(api.importVideos).not.toHaveBeenCalled();
  });

  it("does not match a videos id route against a trailing empty segment", async () => {
    const api = createApi();

    const error = await captureRejection(
      ipcRequest(api, { method: "GET", path: "/videos/" }),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(api.getVideo).not.toHaveBeenCalled();
  });
});

describe("ipcRequest transcript data-proxy routing (ADR-0011)", () => {
  it("routes GET /transcripts?video_id= to transcript:list with the parsed id", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "GET",
      path: "/transcripts?video_id=video-1",
    });

    expect(api.listTranscripts).toHaveBeenCalledExactlyOnceWith("video-1");
  });

  it("routes GET /transcripts with no video_id to transcript:list with an empty string", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/transcripts" });

    expect(api.listTranscripts).toHaveBeenCalledExactlyOnceWith("");
  });

  it("routes GET /transcripts/{id} to transcript:get with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/transcripts/transcript-1" });

    expect(api.getTranscript).toHaveBeenCalledExactlyOnceWith("transcript-1");
    expect(api.listTranscripts).not.toHaveBeenCalled();
  });

  it("routes GET /transcripts/{id}/segments to transcript:get-segments with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "GET",
      path: "/transcripts/transcript-1/segments",
    });

    expect(api.getTranscriptSegments).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
    );
    expect(api.getTranscript).not.toHaveBeenCalled();
  });

  it("does not match a transcripts id route against a trailing empty segment", async () => {
    const api = createApi();

    const error = await captureRejection(
      ipcRequest(api, { method: "GET", path: "/transcripts/" }),
    );

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(api.getTranscript).not.toHaveBeenCalled();
  });

  it("routes GET /transcripts/{id}/speakers to transcript:get-speakers with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "GET",
      path: "/transcripts/transcript-1/speakers",
    });

    expect(api.getTranscriptSpeakers).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
    );
    expect(api.getTranscript).not.toHaveBeenCalled();
  });

  it("routes GET /transcripts/{id}/translations to transcript:get-translations with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "GET",
      path: "/transcripts/transcript-1/translations",
    });

    expect(api.getTranscriptTranslations).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
    );
    expect(api.getTranscript).not.toHaveBeenCalled();
  });

  it("routes GET /transcripts/{id}/tts-outputs to transcript:get-tts-outputs with the captured id", async () => {
    const api = createApi();

    await ipcRequest(api, {
      method: "GET",
      path: "/transcripts/transcript-1/tts-outputs",
    });

    expect(api.getTranscriptTtsOutputs).toHaveBeenCalledExactlyOnceWith(
      "transcript-1",
    );
    expect(api.getTranscript).not.toHaveBeenCalled();
  });
});

describe("ipcRequest settings data-proxy routing (ADR-0019)", () => {
  it("routes GET /settings to settings:get", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/settings" });

    expect(api.getSettings).toHaveBeenCalledOnce();
  });

  it("routes PATCH /settings with the wire body to settings:update", async () => {
    const api = createApi();
    const body = { queue_max_retries: 5, ui_theme: null };

    await ipcRequest(api, { method: "PATCH", path: "/settings", body });

    expect(api.updateSettings).toHaveBeenCalledExactlyOnceWith(body);
  });
});

describe("ipcRequest provider data-proxy routing (ADR-0019)", () => {
  it("routes GET /providers to backend:list-providers", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/providers" });

    expect(api.listProviders).toHaveBeenCalledOnce();
    expect(api.getProviderHealth).not.toHaveBeenCalled();
  });

  it("routes GET /providers/health to backend:get-provider-health", async () => {
    const api = createApi();

    await ipcRequest(api, { method: "GET", path: "/providers/health" });

    expect(api.getProviderHealth).toHaveBeenCalledOnce();
    expect(api.listProviders).not.toHaveBeenCalled();
  });

  it("routes POST /providers/test with the wire body to backend:test-provider", async () => {
    const api = createApi();
    const body = { provider_id: "faster-whisper" };

    await ipcRequest(api, { method: "POST", path: "/providers/test", body });

    expect(api.testProvider).toHaveBeenCalledExactlyOnceWith(body);
  });
});

describe("ipcGet error mapping", () => {
  it("maps a structured IpcError result onto ApiError", async () => {
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/health"));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.message).toBe("The backend could not be reached.");
    expect(error.recoverable).toBe(true);
  });

  it("preserves main-process timeout errors (REQUEST_TIMEOUT)", async () => {
    const api = createApi({
      getSystem: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "REQUEST_TIMEOUT",
          message: "The backend did not respond in time.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/system"));

    expect(error.code).toBe("REQUEST_TIMEOUT");
    expect(error.recoverable).toBe(true);
  });

  it("preserves sender-rejection errors (IPC_SENDER_REJECTED)", async () => {
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "IPC_SENDER_REJECTED",
          message: "The request came from an untrusted sender.",
          recoverable: false,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/health"));

    expect(error.code).toBe("IPC_SENDER_REJECTED");
    expect(error.recoverable).toBe(false);
  });
});

describe("ipcGet cancellation", () => {
  it("rejects with REQUEST_ABORTED when the signal is already aborted", async () => {
    const api = createApi();
    const controller = new AbortController();
    controller.abort();

    const error = await captureRejection(
      ipcGet(api, "/health", controller.signal),
    );

    expect(error.code).toBe("REQUEST_ABORTED");
    expect(error.recoverable).toBe(true);
  });

  it("rejects with REQUEST_ABORTED when aborted while in flight", async () => {
    const api = createApi({
      getHealth: vi.fn().mockReturnValue(new Promise(() => undefined)),
    });
    const controller = new AbortController();

    const pending = ipcGet(api, "/health", controller.signal);
    controller.abort();

    const error = await captureRejection(pending);
    expect(error.code).toBe("REQUEST_ABORTED");
  });
});
