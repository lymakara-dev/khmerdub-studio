import type { z } from "zod";

import { ApiError } from "@/services/api-error";
import { getIpcApi, ipcRequest, type HttpMethod } from "@/services/ipc-client";
import { errorEnvelopeSchema, successEnvelopeSchema } from "@/types/api";

import type { BackendHttpResponse } from "../../electron/ipc/contract";

/**
 * Backend API client for the renderer. Implements the envelope contract
 * from Engineering Handbook part 20: unwraps the success envelope, converts
 * the error envelope into a typed {@link ApiError}, and validates every
 * response payload with Zod.
 *
 * Transport switch (WP-4): inside Electron the preload script exposes
 * `window.khmerdub` and requests are proxied over IPC through the main
 * process (part 06 IPC Layer — the production path). Direct HTTP is the
 * fallback for plain-browser development and tests, where the preload
 * API is absent. The switch lives here so services, hooks, and
 * components are transport-agnostic. Zod validation of the envelope and
 * payload always happens here, in the renderer, regardless of transport.
 */

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
const API_PREFIX = "/api/v1";

/** Default request timeout per handbook part 20 ("Timeouts", API: 30s). */
export const DEFAULT_TIMEOUT_MS = 30_000;

/** Backend origin; configurable via `VITE_API_BASE_URL`. */
export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL;

export interface ApiRequestOptions {
  /**
   * Overrides the default 30 second timeout on the HTTP fallback path.
   * On the IPC path the main process enforces the part 20 timeouts,
   * because only the process that owns the socket can abort the request.
   */
  readonly timeoutMs?: number;
  /** External cancellation signal (e.g. from TanStack Query). */
  readonly signal?: AbortSignal;
}

/**
 * Perform a GET request against the versioned backend API, validate the
 * envelope, and return the unwrapped `data` payload.
 *
 * @throws ApiError for transport failures, timeouts, backend error
 *   envelopes, and contract violations.
 */
export function apiGet<TSchema extends z.ZodType>(
  path: string,
  dataSchema: TSchema,
  options: ApiRequestOptions = {},
): Promise<z.output<TSchema>> {
  return apiRequest("GET", path, undefined, dataSchema, options);
}

/** Perform a POST request with a JSON body. See {@link apiGet}. */
export function apiPost<TSchema extends z.ZodType>(
  path: string,
  body: unknown,
  dataSchema: TSchema,
  options: ApiRequestOptions = {},
): Promise<z.output<TSchema>> {
  return apiRequest("POST", path, body, dataSchema, options);
}

/** Perform a PATCH request with a JSON body. See {@link apiGet}. */
export function apiPatch<TSchema extends z.ZodType>(
  path: string,
  body: unknown,
  dataSchema: TSchema,
  options: ApiRequestOptions = {},
): Promise<z.output<TSchema>> {
  return apiRequest("PATCH", path, body, dataSchema, options);
}

/** Perform a DELETE request. See {@link apiGet}. */
export function apiDelete<TSchema extends z.ZodType>(
  path: string,
  dataSchema: TSchema,
  options: ApiRequestOptions = {},
): Promise<z.output<TSchema>> {
  return apiRequest("DELETE", path, undefined, dataSchema, options);
}

/** Transport-agnostic request pipeline shared by every method helper. */
async function apiRequest<TSchema extends z.ZodType>(
  method: HttpMethod,
  path: string,
  body: unknown,
  dataSchema: TSchema,
  options: ApiRequestOptions,
): Promise<z.output<TSchema>> {
  const ipcApi = getIpcApi();
  const target =
    ipcApi !== undefined ? `ipc ${path}` : `${API_BASE_URL}${API_PREFIX}${path}`;
  const startedAt = performance.now();

  let response: BackendHttpResponse;
  try {
    response =
      ipcApi !== undefined
        ? await ipcRequest(ipcApi, { method, path, body }, options.signal)
        : await httpRequest(method, path, body, options);
  } catch (cause) {
    throw logAndReturn(
      method,
      target,
      startedAt,
      cause instanceof ApiError ? cause : toTransportError(cause),
    );
  }

  let data: z.output<TSchema>;
  try {
    data = unwrapBackendEnvelope(response, dataSchema);
  } catch (cause) {
    throw logAndReturn(
      method,
      target,
      startedAt,
      cause instanceof ApiError ? cause : toTransportError(cause),
    );
  }

  logRequest(method, target, startedAt, response.status, response.requestId);
  return data;
}

/**
 * Validate a raw backend response against the part 20 envelope contract
 * and the endpoint payload schema. Exported for the project shell-command
 * service, whose `project:*` channels return the same raw envelope shape.
 *
 * @throws ApiError carrying the backend error envelope, or
 *   `INVALID_RESPONSE` when the envelope or payload violates the contract.
 */
export function unwrapBackendEnvelope<TSchema extends z.ZodType>(
  response: BackendHttpResponse,
  dataSchema: TSchema,
): z.output<TSchema> {
  const { status, requestId, payload } = response;

  const errorEnvelope = errorEnvelopeSchema.safeParse(payload);
  if (errorEnvelope.success) {
    throw new ApiError(errorEnvelope.data.error, { status, requestId });
  }

  const envelope = successEnvelopeSchema.safeParse(payload);
  const data = envelope.success
    ? dataSchema.safeParse(envelope.data.data)
    : envelope;
  if (!data.success) {
    throw new ApiError(
      {
        code: "INVALID_RESPONSE",
        message: "The backend response did not match the expected schema.",
        recoverable: false,
      },
      { status, requestId, cause: data.error },
    );
  }

  return data.data as z.output<TSchema>;
}

/**
 * HTTP fallback transport for plain-browser development and tests.
 * Enforces the request timeout locally, since no main process exists to
 * do it. Returns the same raw-response shape as the IPC path so the
 * validation above stays transport-agnostic.
 */
async function httpRequest(
  method: HttpMethod,
  path: string,
  body: unknown,
  options: ApiRequestOptions,
): Promise<BackendHttpResponse> {
  const url = `${API_BASE_URL}${API_PREFIX}${path}`;
  const timeoutSignal = AbortSignal.timeout(
    options.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  );
  const signal = options.signal
    ? AbortSignal.any([options.signal, timeoutSignal])
    : timeoutSignal;

  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      signal,
      headers,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (cause) {
    throw toTransportError(cause);
  }

  const requestId = response.headers.get("X-Request-ID") ?? undefined;

  let payload: unknown;
  try {
    payload = await response.json();
  } catch (cause) {
    throw new ApiError(
      {
        code: "INVALID_RESPONSE",
        message: "The backend response was not valid JSON.",
        recoverable: false,
      },
      { status: response.status, requestId, cause },
    );
  }

  return { status: response.status, requestId, payload };
}

/** Map transport-level failures onto client-side error codes. */
function toTransportError(cause: unknown): ApiError {
  if (cause instanceof DOMException && cause.name === "TimeoutError") {
    return new ApiError(
      {
        code: "REQUEST_TIMEOUT",
        message: "The backend did not respond in time.",
        recoverable: true,
      },
      { cause },
    );
  }
  if (cause instanceof DOMException && cause.name === "AbortError") {
    return new ApiError(
      {
        code: "REQUEST_ABORTED",
        message: "The request was cancelled.",
        recoverable: true,
      },
      { cause },
    );
  }
  return new ApiError(
    {
      code: "BACKEND_UNREACHABLE",
      message: "The backend could not be reached.",
      recoverable: true,
    },
    { cause },
  );
}

/** Log target, duration, and status per handbook part 20 ("Logging"). */
function logRequest(
  method: HttpMethod,
  target: string,
  startedAt: number,
  status: number,
  requestId: string | undefined,
): void {
  const durationMs = Math.round(performance.now() - startedAt);
  console.debug(`${method} ${target} ${status} (${durationMs}ms)`, {
    requestId,
  });
}

/** Log a failed request and return the error for throwing at the call site. */
function logAndReturn(
  method: HttpMethod,
  target: string,
  startedAt: number,
  error: ApiError,
): ApiError {
  const durationMs = Math.round(performance.now() - startedAt);
  console.error(`${method} ${target} failed after ${durationMs}ms`, {
    code: error.code,
    status: error.status,
    requestId: error.requestId,
    recoverable: error.recoverable,
  });
  return error;
}
