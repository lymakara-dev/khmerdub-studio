import type { z } from "zod";

import { ApiError } from "@/services/api-error";
import { errorEnvelopeSchema, successEnvelopeSchema } from "@/types/api";

/**
 * Base HTTP client for the FastAPI backend. Implements the envelope contract
 * from Engineering Handbook part 20: unwraps the success envelope, converts
 * the error envelope into a typed {@link ApiError}, and validates every
 * response payload with Zod.
 */

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
const API_PREFIX = "/api/v1";

/** Default request timeout per handbook part 20 ("Timeouts", API: 30s). */
export const DEFAULT_TIMEOUT_MS = 30_000;

/** Backend origin; configurable via `VITE_API_BASE_URL`. */
export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL;

export interface ApiRequestOptions {
  /** Overrides the default 30 second timeout. */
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
export async function apiGet<TSchema extends z.ZodType>(
  path: string,
  dataSchema: TSchema,
  options: ApiRequestOptions = {},
): Promise<z.output<TSchema>> {
  const url = `${API_BASE_URL}${API_PREFIX}${path}`;
  const timeoutSignal = AbortSignal.timeout(
    options.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  );
  const signal = options.signal
    ? AbortSignal.any([options.signal, timeoutSignal])
    : timeoutSignal;
  const startedAt = performance.now();

  let response: Response;
  try {
    response = await fetch(url, {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (cause) {
    throw logAndReturn(url, startedAt, toTransportError(cause));
  }

  const requestId = response.headers.get("X-Request-ID") ?? undefined;

  let payload: unknown;
  try {
    payload = await response.json();
  } catch (cause) {
    throw logAndReturn(
      url,
      startedAt,
      new ApiError(
        {
          code: "INVALID_RESPONSE",
          message: "The backend response was not valid JSON.",
          recoverable: false,
        },
        { status: response.status, requestId, cause },
      ),
    );
  }

  const errorEnvelope = errorEnvelopeSchema.safeParse(payload);
  if (errorEnvelope.success) {
    throw logAndReturn(
      url,
      startedAt,
      new ApiError(errorEnvelope.data.error, {
        status: response.status,
        requestId,
      }),
    );
  }

  const envelope = successEnvelopeSchema.safeParse(payload);
  const data = envelope.success
    ? dataSchema.safeParse(envelope.data.data)
    : envelope;
  if (!data.success) {
    throw logAndReturn(
      url,
      startedAt,
      new ApiError(
        {
          code: "INVALID_RESPONSE",
          message: "The backend response did not match the expected schema.",
          recoverable: false,
        },
        { status: response.status, requestId, cause: data.error },
      ),
    );
  }

  logRequest(url, startedAt, response.status, requestId);
  return data.data as z.output<TSchema>;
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

/** Log endpoint, duration, and status per handbook part 20 ("Logging"). */
function logRequest(
  url: string,
  startedAt: number,
  status: number,
  requestId: string | undefined,
): void {
  const durationMs = Math.round(performance.now() - startedAt);
  console.debug(`GET ${url} ${status} (${durationMs}ms)`, { requestId });
}

/** Log a failed request and return the error for throwing at the call site. */
function logAndReturn(url: string, startedAt: number, error: ApiError): ApiError {
  const durationMs = Math.round(performance.now() - startedAt);
  console.error(`GET ${url} failed after ${durationMs}ms`, {
    code: error.code,
    status: error.status,
    requestId: error.requestId,
    recoverable: error.recoverable,
  });
  return error;
}
