/**
 * Renderer API client tests (handbook part 20, Response Format /
 * Timeouts; part 06, IPC Layer).
 *
 * Covers both transports:
 * - IPC path: used whenever the preload API is present; the part 20
 *   envelope is validated in the renderer; no renderer HTTP happens.
 * - HTTP fallback: used only without the preload API (plain-browser
 *   development); enforces the timeout locally.
 *
 * Also covers the error mapping onto the structured client-side codes:
 * envelope error codes, INVALID_RESPONSE, REQUEST_TIMEOUT,
 * REQUEST_ABORTED, BACKEND_UNREACHABLE, and IPC_CHANNEL_MISSING.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { apiGet } from "@/services/api-client";
import { ApiError } from "@/services/api-error";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const dataSchema = z.object({ status: z.string() });

const successEnvelope = {
  success: true,
  data: { status: "ok" },
  meta: {},
};

const errorEnvelope = {
  success: false,
  error: {
    code: "JOB_NOT_FOUND",
    message: "Requested job does not exist.",
    recoverable: true,
  },
};

function ipcResult(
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

function stubIpcApi(getHealth: () => Promise<IpcResult<BackendHttpResponse>>) {
  const api: Partial<KhmerDubApi> = { getHealth: vi.fn(getHealth) };
  vi.stubGlobal("khmerdub", api);
  return api;
}

function jsonResponse(
  body: unknown,
  init: { status?: number; requestId?: string } = {},
): Response {
  const headers = new Headers({ "Content-Type": "application/json" });
  if (init.requestId !== undefined) {
    headers.set("X-Request-ID", init.requestId);
  }
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers,
  });
}

function stubFetch(implementation: typeof fetch): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(implementation);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/**
 * A fetch that never answers and, like a real browser fetch, rejects
 * with a DOMException from the global realm when its signal aborts.
 */
function abortAwareFetch(
  _url: string | URL | Request,
  init?: RequestInit,
): Promise<Response> {
  return new Promise<Response>((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => {
      const reason = init.signal?.reason as Error;
      reject(new DOMException(reason.message, reason.name));
    });
  });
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
  // The client logs every request per part 20 (Logging); keep the test
  // output clean without asserting on log formatting.
  vi.spyOn(console, "debug").mockImplementation(() => undefined);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("IPC transport (preload API present)", () => {
  it("proxies over IPC and never performs renderer HTTP", async () => {
    const fetchMock = stubFetch(() => {
      throw new Error("renderer HTTP must not be used on the IPC path");
    });
    const api = stubIpcApi(() => Promise.resolve(ipcResult(successEnvelope)));

    const data = await apiGet("/health", dataSchema);

    expect(data).toEqual({ status: "ok" });
    expect(api.getHealth).toHaveBeenCalledOnce();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("converts a backend error envelope into ApiError with status and requestId", async () => {
    stubIpcApi(() =>
      Promise.resolve(ipcResult(errorEnvelope, { status: 404, requestId: "req-7" })),
    );

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("JOB_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
    expect(error.requestId).toBe("req-7");
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi(() =>
      Promise.resolve(
        ipcResult({ success: true, data: { unexpected: 1 }, meta: {} }),
      ),
    );

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("rejects a malformed envelope with INVALID_RESPONSE", async () => {
    stubIpcApi(() => Promise.resolve(ipcResult({ hello: "world" })));

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("INVALID_RESPONSE");
  });

  it("propagates main-process transport errors as ApiError", async () => {
    stubIpcApi(() =>
      Promise.resolve({
        ok: false,
        error: {
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        },
      }),
    );

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });

  it("fails loudly with IPC_CHANNEL_MISSING instead of falling back to HTTP", async () => {
    const fetchMock = stubFetch(() => {
      throw new Error("renderer HTTP must not be used on the IPC path");
    });
    stubIpcApi(() => Promise.resolve(ipcResult(successEnvelope)));

    const error = await captureRejection(apiGet("/projects", dataSchema));

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("requests the versioned endpoint and unwraps the envelope", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope, { requestId: "req-http" })),
    );

    const data = await apiGet("/health", dataSchema);

    expect(data).toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/health");
    expect(init.headers).toEqual({ Accept: "application/json" });
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it("converts a backend error envelope into ApiError with status and requestId", async () => {
    stubFetch(() =>
      Promise.resolve(
        jsonResponse(errorEnvelope, { status: 404, requestId: "req-8" }),
      ),
    );

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("JOB_NOT_FOUND");
    expect(error.status).toBe(404);
    expect(error.requestId).toBe("req-8");
  });

  it("maps a non-JSON body to INVALID_RESPONSE, preserving the status", async () => {
    stubFetch(() =>
      Promise.resolve(new Response("<html>oops</html>", { status: 502 })),
    );

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.status).toBe(502);
  });

  it("enforces the timeout locally and maps it to REQUEST_TIMEOUT", async () => {
    // A backend that never answers: only the client's own timeout signal
    // settles the request.
    stubFetch(abortAwareFetch);

    const error = await captureRejection(
      apiGet("/health", dataSchema, { timeoutMs: 25 }),
    );

    expect(error.code).toBe("REQUEST_TIMEOUT");
    expect(error.recoverable).toBe(true);
  });

  it("maps caller cancellation to REQUEST_ABORTED", async () => {
    stubFetch(abortAwareFetch);
    const controller = new AbortController();

    const pending = apiGet("/health", dataSchema, {
      signal: controller.signal,
    });
    controller.abort();

    const error = await captureRejection(pending);
    expect(error.code).toBe("REQUEST_ABORTED");
    expect(error.recoverable).toBe(true);
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(apiGet("/health", dataSchema));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
