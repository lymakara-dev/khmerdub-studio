/**
 * Main-process HTTP client for the FastAPI backend (handbook part 12,
 * Backend Client; part 20, Timeouts).
 *
 * Data bridge (Phase 2 WP-4; Phase 5 WP-2): performs HTTP requests on
 * behalf of the renderer and
 * returns the raw JSON envelope inside an {@link IpcResult}. This client
 * handles transport concerns only — timeouts, connection failures, JSON
 * decoding. Business payload validation (Zod) deliberately stays in the
 * renderer service layer, which owns the part 20 envelope schemas.
 *
 * Timeout placement: transport timeouts are enforced HERE, and only
 * here, for the IPC path. The main process owns the HTTP socket; the
 * renderer cannot abort a fetch it never started, so a renderer-side
 * timer could only abandon the promise, not free the connection.
 * Part 20 values (health 5s, API 30s) come from {@link BackendConfig}.
 *
 * Error codes mirror the renderer's client-side transport codes
 * (accepted by lead ruling in TASKS.md): REQUEST_TIMEOUT,
 * BACKEND_UNREACHABLE, INVALID_RESPONSE — so the renderer maps IPC
 * failures onto the same ApiError surface as HTTP failures.
 */

import type { BackendConfig } from "./config";
import type { BackendHttpResponse, IpcError, IpcResult } from "./ipc/contract";
import { createLogger } from "./logger";

const logger = createLogger("backend-client");

/** Versioned API base path per handbook part 20 (API Versioning). */
const API_PREFIX = "/api/v1";

/** HTTP methods used by the part 20 endpoints proxied over IPC. */
type HttpMethod = "GET" | "POST" | "PATCH" | "DELETE";

export class BackendHttpClient {
  private readonly config: BackendConfig;

  constructor(config: BackendConfig) {
    this.config = config;
  }

  /**
   * GET `path` under `/api/v1` and return the raw JSON body.
   * Never rejects: every failure maps to a structured {@link IpcError}.
   */
  get(path: string, timeoutMs: number): Promise<IpcResult<BackendHttpResponse>> {
    return this.request("GET", path, timeoutMs);
  }

  /** POST `body` as JSON to `path` under `/api/v1`. Never rejects. */
  post(
    path: string,
    body: unknown,
    timeoutMs: number,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return this.request("POST", path, timeoutMs, body);
  }

  /** PATCH `path` under `/api/v1` with a JSON `body`. Never rejects. */
  patch(
    path: string,
    body: unknown,
    timeoutMs: number,
  ): Promise<IpcResult<BackendHttpResponse>> {
    return this.request("PATCH", path, timeoutMs, body);
  }

  /** DELETE `path` under `/api/v1`. Never rejects. */
  delete(path: string, timeoutMs: number): Promise<IpcResult<BackendHttpResponse>> {
    return this.request("DELETE", path, timeoutMs);
  }

  private async request(
    method: HttpMethod,
    path: string,
    timeoutMs: number,
    body?: unknown,
  ): Promise<IpcResult<BackendHttpResponse>> {
    const url = `${this.config.baseUrl}${API_PREFIX}${path}`;
    const startedAt = Date.now();

    const headers: Record<string, string> = { Accept: "application/json" };
    const init: RequestInit = {
      method,
      signal: AbortSignal.timeout(timeoutMs),
      headers,
    };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }

    let response: Response;
    try {
      response = await fetch(url, init);
    } catch (cause) {
      return this.fail(method, url, startedAt, toTransportError(cause, timeoutMs));
    }

    const requestId = response.headers.get("X-Request-ID") ?? undefined;
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      return this.fail(method, url, startedAt, {
        code: "INVALID_RESPONSE",
        message: "The backend response was not valid JSON.",
        recoverable: false,
      });
    }

    // Log endpoint, duration, and status per part 20 (Logging). Bodies
    // are never logged (they carry user data such as project names).
    // Non-2xx statuses are forwarded as-is: the backend's error envelope
    // inside `payload` is the renderer's to interpret.
    logger.info(
      `${method} ${url} ${String(response.status)} (${String(Date.now() - startedAt)}ms)`,
    );
    return { ok: true, data: { status: response.status, requestId, payload } };
  }

  private fail(
    method: HttpMethod,
    url: string,
    startedAt: number,
    error: IpcError,
  ): IpcResult<BackendHttpResponse> {
    logger.error(
      `${method} ${url} failed after ${String(Date.now() - startedAt)}ms: ${error.code}`,
      error.details,
    );
    return { ok: false, error };
  }
}

/** Map fetch failures onto the shared client-side transport codes. */
function toTransportError(cause: unknown, timeoutMs: number): IpcError {
  if (cause instanceof Error && cause.name === "TimeoutError") {
    return {
      code: "REQUEST_TIMEOUT",
      message: "The backend did not respond in time.",
      details: { timeoutMs },
      recoverable: true,
    };
  }
  return {
    code: "BACKEND_UNREACHABLE",
    message: "The backend could not be reached.",
    details: { reason: cause instanceof Error ? cause.message : String(cause) },
    recoverable: true,
  };
}
