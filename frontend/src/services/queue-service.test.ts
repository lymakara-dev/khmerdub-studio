/**
 * Queue/jobs data-plane service tests (handbook part 20, /queue, /jobs;
 * ADR-0008). Covers both transports — the IPC data proxies used inside
 * Electron and the HTTP fallback for plain-browser development — plus
 * wire-format mapping (snake_case payloads, camelCase results) and error
 * mapping onto structured ApiError codes.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  cancelJob,
  getJobLogs,
  getJobRecord,
  getJobRenderJobs,
  getJobStages,
  getQueueStatus,
  listJobRecords,
  pauseJob,
  resumeJob,
  retryJob,
  startJob,
} from "@/services/queue-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireJob = {
  id: "11111111-1111-4111-8111-111111111111",
  video_id: "22222222-2222-4222-8222-222222222222",
  status: "waiting",
  stage: "validate",
  progress: 0,
  priority: 10,
  retry_count: 0,
  error_code: null,
  error_message: null,
  created_at: "2026-07-06T09:00:00Z",
  updated_at: "2026-07-06T09:00:00Z",
};

const camelJob = {
  id: wireJob.id,
  videoId: wireJob.video_id,
  status: "waiting",
  stage: "validate",
  progress: 0,
  priority: 10,
  retryCount: 0,
  errorCode: null,
  errorMessage: null,
  createdAt: "2026-07-06T09:00:00Z",
  updatedAt: "2026-07-06T09:00:00Z",
};

const wireStage = {
  stage: "validate",
  completed: true,
  duration_ms: 120,
  metadata_json: null,
  created_at: "2026-07-06T09:00:00Z",
  updated_at: "2026-07-06T09:00:05Z",
};

const camelStage = {
  stage: "validate",
  completed: true,
  durationMs: 120,
  metadataJson: null,
  createdAt: "2026-07-06T09:00:00Z",
  updatedAt: "2026-07-06T09:00:05Z",
};

const wireRenderJob = {
  id: "33333333-3333-4333-8333-333333333333",
  job_id: "11111111-1111-4111-8111-111111111111",
  encoder: "h264_nvenc",
  preset: "standard",
  output_path: "media/22222222-2222-4222-8222-222222222222/rendering/out.mp4",
  completed: true,
  render_duration_ms: 4200,
  created_at: "2026-07-10T09:00:00Z",
  updated_at: "2026-07-10T09:00:00Z",
};

const camelRenderJob = {
  id: wireRenderJob.id,
  jobId: wireRenderJob.job_id,
  encoder: "h264_nvenc",
  preset: "standard",
  outputPath: wireRenderJob.output_path,
  completed: true,
  renderDurationMs: 4200,
  createdAt: "2026-07-10T09:00:00Z",
  updatedAt: "2026-07-10T09:00:00Z",
};

const wireLog = {
  timestamp: "2026-07-06T09:00:05Z",
  level: "info",
  stage: "validate",
  message: "Stage completed",
};

const wireQueueStatus = {
  counts_by_status: { waiting: 1, running: 1 },
  running_job_ids: { ai: [wireJob.id] },
  waiting_count: 1,
};

const camelQueueStatus = {
  countsByStatus: { waiting: 1, running: 1 },
  runningJobIds: { ai: [wireJob.id] },
  waitingCount: 1,
};

const notFoundEnvelope = {
  success: false,
  error: {
    code: "JOB_NOT_FOUND",
    message: "The requested job does not exist.",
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
  it("lists jobs through backend:list-jobs and maps to camelCase", async () => {
    const api = stubIpcApi({
      listJobRecords: vi.fn().mockResolvedValue(ipcOk(envelope([wireJob]))),
    });

    const jobs = await listJobRecords();

    expect(jobs).toEqual([camelJob]);
    expect(api.listJobRecords).toHaveBeenCalledExactlyOnceWith(undefined);
  });

  it("forwards an ADR-0008 status filter to backend:list-jobs", async () => {
    const api = stubIpcApi({
      listJobRecords: vi.fn().mockResolvedValue(ipcOk(envelope([wireJob]))),
    });

    await listJobRecords("running");

    expect(api.listJobRecords).toHaveBeenCalledExactlyOnceWith("running");
  });

  it("fetches a single job through backend:get-job", async () => {
    const api = stubIpcApi({
      getJobRecord: vi.fn().mockResolvedValue(ipcOk(envelope(wireJob))),
    });

    const job = await getJobRecord(wireJob.id);

    expect(job).toEqual(camelJob);
    expect(api.getJobRecord).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("fetches job stages through backend:get-job-stages", async () => {
    const api = stubIpcApi({
      getJobStages: vi.fn().mockResolvedValue(ipcOk(envelope([wireStage]))),
    });

    const stages = await getJobStages(wireJob.id);

    expect(stages).toEqual([camelStage]);
    expect(api.getJobStages).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("fetches job logs through backend:get-job-logs", async () => {
    const api = stubIpcApi({
      getJobLogs: vi.fn().mockResolvedValue(ipcOk(envelope([wireLog]))),
    });

    const logs = await getJobLogs(wireJob.id);

    expect(logs).toEqual([wireLog]);
    expect(api.getJobLogs).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("fetches render records through backend:get-job-render-jobs and maps to camelCase (ADR-0016)", async () => {
    const api = stubIpcApi({
      getJobRenderJobs: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireRenderJob]))),
    });

    const renderJobs = await getJobRenderJobs(wireJob.id);

    expect(renderJobs).toEqual([camelRenderJob]);
    expect(api.getJobRenderJobs).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("maps JOB_NOT_FOUND on the render-jobs endpoint onto ApiError", async () => {
    stubIpcApi({
      getJobRenderJobs: vi
        .fn()
        .mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getJobRenderJobs("missing"));

    expect(error.code).toBe("JOB_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("fetches queue status through backend:get-queue-status", async () => {
    const api = stubIpcApi({
      getQueueStatus: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireQueueStatus))),
    });

    const status = await getQueueStatus();

    expect(status).toEqual(camelQueueStatus);
    expect(api.getQueueStatus).toHaveBeenCalledOnce();
  });

  it("starts a job through queue:start", async () => {
    const api = stubIpcApi({
      startJob: vi.fn().mockResolvedValue(ipcOk(envelope(wireJob))),
    });

    const job = await startJob(wireJob.id);

    expect(job).toEqual(camelJob);
    expect(api.startJob).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("pauses a job through queue:pause and returns null", async () => {
    const api = stubIpcApi({
      pauseJob: vi.fn().mockResolvedValue(ipcOk(envelope(null))),
    });

    await expect(pauseJob(wireJob.id)).resolves.toBeNull();
    expect(api.pauseJob).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("resumes a job through queue:resume", async () => {
    const api = stubIpcApi({
      resumeJob: vi.fn().mockResolvedValue(ipcOk(envelope(wireJob))),
    });

    const job = await resumeJob(wireJob.id);

    expect(job).toEqual(camelJob);
    expect(api.resumeJob).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("cancels a job through queue:cancel and returns null", async () => {
    const api = stubIpcApi({
      cancelJob: vi.fn().mockResolvedValue(ipcOk(envelope(null))),
    });

    await expect(cancelJob(wireJob.id)).resolves.toBeNull();
    expect(api.cancelJob).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("retries a job through queue:retry", async () => {
    const api = stubIpcApi({
      retryJob: vi.fn().mockResolvedValue(ipcOk(envelope(wireJob))),
    });

    const job = await retryJob(wireJob.id);

    expect(job).toEqual(camelJob);
    expect(api.retryJob).toHaveBeenCalledExactlyOnceWith(wireJob.id);
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubIpcApi({
      getJobRecord: vi.fn().mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getJobRecord("missing"));

    expect(error.code).toBe("JOB_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("rejects a payload that fails ADR-0008 schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      listJobRecords: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([{ ...wireJob, status: "bogus" }]))),
    });

    const error = await captureRejection(listJobRecords());

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("propagates main-process transport errors as ApiError", async () => {
    stubIpcApi({
      getQueueStatus: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(getQueueStatus());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists jobs from GET /api/v1/jobs", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireJob]))),
    );

    const jobs = await listJobRecords();

    expect(jobs).toEqual([camelJob]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/jobs");
    expect(init.method).toBe("GET");
  });

  it("appends the status filter as a query parameter", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireJob]))),
    );

    await listJobRecords("running");

    const [url] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/jobs?status=running");
  });

  it("starts a job with a JSON POST body carrying job_id", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireJob))),
    );

    await startJob(wireJob.id);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/queue/start");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ job_id: wireJob.id });
  });

  it("fetches render records from GET /api/v1/jobs/{id}/render-jobs", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireRenderJob]))),
    );

    const renderJobs = await getJobRenderJobs(wireJob.id);

    expect(renderJobs).toEqual([camelRenderJob]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/jobs/${wireJob.id}/render-jobs`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches queue status from GET /api/v1/queue/status", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireQueueStatus))),
    );

    const status = await getQueueStatus();

    expect(status).toEqual(camelQueueStatus);
    const [url] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/queue/status");
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubFetch(() => Promise.resolve(jsonResponse(notFoundEnvelope, { status: 404 })));

    const error = await captureRejection(getJobRecord("missing"));

    expect(error.code).toBe("JOB_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(listJobRecords());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
