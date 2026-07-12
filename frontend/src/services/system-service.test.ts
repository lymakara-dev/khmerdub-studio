/**
 * System metrics data-plane service tests (handbook part 20,
 * /system/metrics; ADR-0020 WP-1/WP-3). Covers both transports — the IPC
 * data proxy used inside Electron and the HTTP fallback for plain-browser
 * development — plus wire-format mapping (snake_case -> camelCase,
 * including the nested `provider_latency` entries) and null-field
 * pass-through for platform-unmeasurable resource figures.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import { getSystemMetrics } from "@/services/system-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireMetrics = {
  cpu_load_ratio: 0.42,
  ram_free_bytes: 8_000_000_000,
  disk_free_bytes: 120_000_000_000,
  disk_total_bytes: 512_000_000_000,
  gpu_available: true,
  vram_free_bytes: 4_000_000_000,
  vram_total_bytes: 8_000_000_000,
  queue_counts_by_status: { waiting: 2, running: 1 },
  queue_running_job_ids: { ai: ["job-1"], render: [] },
  queue_waiting_count: 2,
  provider_latency: [
    {
      provider_id: "faster-whisper",
      stage: "speech_recognition",
      average_duration_ms: 1234.5,
      sample_count: 7,
    },
  ],
};

const camelMetrics = {
  cpuLoadRatio: 0.42,
  ramFreeBytes: 8_000_000_000,
  diskFreeBytes: 120_000_000_000,
  diskTotalBytes: 512_000_000_000,
  gpuAvailable: true,
  vramFreeBytes: 4_000_000_000,
  vramTotalBytes: 8_000_000_000,
  queueCountsByStatus: { waiting: 2, running: 1 },
  queueRunningJobIds: { ai: ["job-1"], render: [] },
  queueWaitingCount: 2,
  providerLatency: [
    {
      providerId: "faster-whisper",
      stage: "speech_recognition",
      averageDurationMs: 1234.5,
      sampleCount: 7,
    },
  ],
};

/** Unmeasurable-on-this-platform wire shape: no GPU, no CPU/RAM reading. */
const wireMetricsUnavailable = {
  cpu_load_ratio: null,
  ram_free_bytes: null,
  disk_free_bytes: 120_000_000_000,
  disk_total_bytes: 512_000_000_000,
  gpu_available: false,
  vram_free_bytes: null,
  vram_total_bytes: null,
  queue_counts_by_status: {},
  queue_running_job_ids: {},
  queue_waiting_count: 0,
  provider_latency: [],
};

const camelMetricsUnavailable = {
  cpuLoadRatio: null,
  ramFreeBytes: null,
  diskFreeBytes: 120_000_000_000,
  diskTotalBytes: 512_000_000_000,
  gpuAvailable: false,
  vramFreeBytes: null,
  vramTotalBytes: null,
  queueCountsByStatus: {},
  queueRunningJobIds: {},
  queueWaitingCount: 0,
  providerLatency: [],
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
  it("fetches system metrics through backend:get-system-metrics and maps to camelCase", async () => {
    const api = stubIpcApi({
      getSystemMetrics: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireMetrics))),
    });

    const metrics = await getSystemMetrics();

    expect(metrics).toEqual(camelMetrics);
    expect(api.getSystemMetrics).toHaveBeenCalledOnce();
  });

  it("passes through null fields for platform-unmeasurable resources", async () => {
    stubIpcApi({
      getSystemMetrics: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireMetricsUnavailable))),
    });

    const metrics = await getSystemMetrics();

    expect(metrics).toEqual(camelMetricsUnavailable);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      getSystemMetrics: vi
        .fn()
        .mockResolvedValue(
          ipcOk(envelope({ ...wireMetrics, gpu_available: "yes" })),
        ),
    });

    const error = await captureRejection(getSystemMetrics());

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("fetches system metrics from GET /api/v1/system/metrics", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireMetrics))),
    );

    const metrics = await getSystemMetrics();

    expect(metrics).toEqual(camelMetrics);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/system/metrics");
    expect(init.method).toBe("GET");
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(getSystemMetrics());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
