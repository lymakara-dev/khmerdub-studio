/**
 * Provider management data-plane service tests (handbook part 20,
 * /providers; ADR-0019). Covers both transports — the IPC data proxies
 * used inside Electron and the HTTP fallback for plain-browser
 * development — plus wire-format mapping (`model_loaded` ->
 * `modelLoaded`) and error mapping onto structured ApiError codes.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  getProviderHealth,
  listProviders,
  testProvider,
} from "@/services/provider-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireProvider = {
  id: "faster-whisper",
  name: "Faster-Whisper",
  category: "speech",
};

const wireHealth = {
  id: "faster-whisper",
  name: "Faster-Whisper",
  category: "speech",
  status: "ok",
  version: "1.0.0",
  model: "medium",
  model_loaded: false,
};

const camelHealth = {
  id: "faster-whisper",
  name: "Faster-Whisper",
  category: "speech",
  status: "ok",
  version: "1.0.0",
  model: "medium",
  modelLoaded: false,
};

const notFoundEnvelope = {
  success: false,
  error: {
    code: "PROVIDER_NOT_FOUND",
    message: "No provider registered with id 'bogus'.",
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
  it("lists providers through backend:list-providers", async () => {
    const api = stubIpcApi({
      listProviders: vi.fn().mockResolvedValue(ipcOk(envelope([wireProvider]))),
    });

    const providers = await listProviders();

    expect(providers).toEqual([wireProvider]);
    expect(api.listProviders).toHaveBeenCalledOnce();
  });

  it("fetches all provider health through backend:get-provider-health and maps to camelCase", async () => {
    const api = stubIpcApi({
      getProviderHealth: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireHealth]))),
    });

    const health = await getProviderHealth();

    expect(health).toEqual([camelHealth]);
    expect(api.getProviderHealth).toHaveBeenCalledOnce();
  });

  it("tests one provider through backend:test-provider with the id wrapped as provider_id", async () => {
    const api = stubIpcApi({
      testProvider: vi.fn().mockResolvedValue(ipcOk(envelope(wireHealth))),
    });

    const health = await testProvider("faster-whisper");

    expect(health).toEqual(camelHealth);
    expect(api.testProvider).toHaveBeenCalledExactlyOnceWith({
      provider_id: "faster-whisper",
    });
  });

  it("maps a 404 PROVIDER_NOT_FOUND envelope onto ApiError", async () => {
    stubIpcApi({
      testProvider: vi
        .fn()
        .mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(testProvider("bogus"));

    expect(error.code).toBe("PROVIDER_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      listProviders: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([{ ...wireProvider, category: "bogus" }]))),
    });

    const error = await captureRejection(listProviders());

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists providers from GET /api/v1/providers", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireProvider]))),
    );

    const providers = await listProviders();

    expect(providers).toEqual([wireProvider]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/providers");
    expect(init.method).toBe("GET");
  });

  it("fetches health from GET /api/v1/providers/health", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireHealth]))),
    );

    const health = await getProviderHealth();

    expect(health).toEqual([camelHealth]);
    const [url] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/providers/health");
  });

  it("tests one provider with a JSON POST body carrying provider_id", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireHealth))),
    );

    await testProvider("faster-whisper");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/providers/test");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      provider_id: "faster-whisper",
    });
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse(notFoundEnvelope, { status: 404 })),
    );

    const error = await captureRejection(testProvider("bogus"));

    expect(error.code).toBe("PROVIDER_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(listProviders());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
