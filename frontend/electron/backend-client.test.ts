/**
 * Main-process backend HTTP client tests (handbook part 12, Backend
 * Client; part 20, Timeouts / Logging).
 *
 * Covers URL construction under /api/v1, X-Request-ID forwarding,
 * non-2xx envelope passthrough, JSON decoding failures, real timeout
 * enforcement via AbortSignal.timeout, and the mapping of every
 * transport failure onto structured IpcError codes. The client must
 * never reject — every failure resolves to `{ ok: false, error }`.
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { BackendHttpClient } from "./backend-client";
import type { BackendConfig } from "./config";

vi.mock("./logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

const BASE_URL = "http://127.0.0.1:8000";

const config: BackendConfig = {
  host: "127.0.0.1",
  port: 8000,
  baseUrl: BASE_URL,
  healthUrl: `${BASE_URL}/api/v1/health`,
  eventsUrl: `${BASE_URL}/api/v1/events`,
  spawn: { command: "uv", args: [], cwd: "/opt/khmerdub" },
  healthRequestTimeoutMs: 5_000,
  apiRequestTimeoutMs: 30_000,
  healthPollIntervalMs: 500,
  startupTimeoutMs: 30_000,
  shutdownTimeoutMs: 5_000,
  sseReconnectDelayMs: 2_000,
};

const successEnvelope = {
  success: true,
  data: { status: "ok", database: "ok" },
  meta: {},
};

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

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("BackendHttpClient.get", () => {
  it("requests the path under /api/v1 with a JSON Accept header and abort signal", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope)),
    );
    const client = new BackendHttpClient(config);

    await client.get("/health", config.healthRequestTimeoutMs);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${BASE_URL}/api/v1/health`);
    expect(init.headers).toEqual({ Accept: "application/json" });
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it("returns status, X-Request-ID, and the raw payload on success", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope, { requestId: "req-42" })),
    );
    const client = new BackendHttpClient(config);

    const result = await client.get("/health", config.healthRequestTimeoutMs);

    expect(result).toEqual({
      ok: true,
      data: { status: 200, requestId: "req-42", payload: successEnvelope },
    });
  });

  it("omits requestId when the backend sends no X-Request-ID header", async () => {
    stubFetch(() => Promise.resolve(jsonResponse(successEnvelope)));
    const client = new BackendHttpClient(config);

    const result = await client.get("/health", config.healthRequestTimeoutMs);

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.requestId).toBeUndefined();
    }
  });

  it("forwards non-2xx responses as-is for the renderer to interpret", async () => {
    const errorEnvelope = {
      success: false,
      error: {
        code: "JOB_NOT_FOUND",
        message: "Requested job does not exist.",
        recoverable: true,
      },
    };
    stubFetch(() =>
      Promise.resolve(jsonResponse(errorEnvelope, { status: 404 })),
    );
    const client = new BackendHttpClient(config);

    const result = await client.get("/system", config.apiRequestTimeoutMs);

    expect(result).toEqual({
      ok: true,
      data: { status: 404, requestId: undefined, payload: errorEnvelope },
    });
  });

  it("maps a non-JSON body to INVALID_RESPONSE", async () => {
    stubFetch(() =>
      Promise.resolve(new Response("<html>oops</html>", { status: 200 })),
    );
    const client = new BackendHttpClient(config);

    const result = await client.get("/health", config.healthRequestTimeoutMs);

    expect(result).toEqual({
      ok: false,
      error: {
        code: "INVALID_RESPONSE",
        message: "The backend response was not valid JSON.",
        recoverable: false,
      },
    });
  });

  it("enforces the timeout and maps it to REQUEST_TIMEOUT", async () => {
    // A backend that never answers: the promise settles only when the
    // client's own AbortSignal.timeout fires.
    stubFetch(
      (_url, init) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(init.signal?.reason as Error);
          });
        }),
    );
    const client = new BackendHttpClient(config);

    const result = await client.get("/health", 25);

    expect(result).toEqual({
      ok: false,
      error: {
        code: "REQUEST_TIMEOUT",
        message: "The backend did not respond in time.",
        details: { timeoutMs: 25 },
        recoverable: true,
      },
    });
  });

  it("maps connection failures to BACKEND_UNREACHABLE with the cause preserved", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));
    const client = new BackendHttpClient(config);

    const result = await client.get("/health", config.healthRequestTimeoutMs);

    expect(result).toEqual({
      ok: false,
      error: {
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        details: { reason: "fetch failed" },
        recoverable: true,
      },
    });
  });

  it("never rejects, even for non-Error failure causes", async () => {
    stubFetch(() => Promise.reject("socket hangup"));
    const client = new BackendHttpClient(config);

    await expect(
      client.get("/health", config.healthRequestTimeoutMs),
    ).resolves.toEqual({
      ok: false,
      error: {
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        details: { reason: "socket hangup" },
        recoverable: true,
      },
    });
  });

  it("sends no request body and no Content-Type header", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope)),
    );
    const client = new BackendHttpClient(config);

    await client.get("/projects", config.apiRequestTimeoutMs);

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
    expect(init.headers).toEqual({ Accept: "application/json" });
  });
});

describe("BackendHttpClient write methods", () => {
  const projectBody = {
    name: "Demo Project",
    root_path: "/media/demo",
    description: null,
  };

  it("post sends the JSON body with a Content-Type header", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope, { status: 201 })),
    );
    const client = new BackendHttpClient(config);

    const result = await client.post(
      "/projects",
      projectBody,
      config.apiRequestTimeoutMs,
    );

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${BASE_URL}/api/v1/projects`);
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({
      Accept: "application/json",
      "Content-Type": "application/json",
    });
    expect(init.body).toBe(JSON.stringify(projectBody));
    expect(init.signal).toBeInstanceOf(AbortSignal);
    expect(result).toEqual({
      ok: true,
      data: { status: 201, requestId: undefined, payload: successEnvelope },
    });
  });

  it("patch sends the JSON body and preserves null fields", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(successEnvelope)),
    );
    const client = new BackendHttpClient(config);
    const updates = { description: null, mark_opened: true };

    await client.patch("/projects/abc", updates, config.apiRequestTimeoutMs);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${BASE_URL}/api/v1/projects/abc`);
    expect(init.method).toBe("PATCH");
    expect(init.body).toBe('{"description":null,"mark_opened":true}');
  });

  it("delete sends no body and forwards the envelope", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse({ success: true, data: null, meta: {} })),
    );
    const client = new BackendHttpClient(config);

    const result = await client.delete("/projects/abc", config.apiRequestTimeoutMs);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${BASE_URL}/api/v1/projects/abc`);
    expect(init.method).toBe("DELETE");
    expect(init.body).toBeUndefined();
    expect(init.headers).toEqual({ Accept: "application/json" });
    expect(result).toEqual({
      ok: true,
      data: {
        status: 200,
        requestId: undefined,
        payload: { success: true, data: null, meta: {} },
      },
    });
  });

  it("maps write-path transport failures to structured errors, never rejecting", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));
    const client = new BackendHttpClient(config);

    await expect(
      client.post("/projects", projectBody, config.apiRequestTimeoutMs),
    ).resolves.toEqual({
      ok: false,
      error: {
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        details: { reason: "fetch failed" },
        recoverable: true,
      },
    });
  });
});
