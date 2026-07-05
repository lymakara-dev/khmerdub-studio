import type { ApiErrorDetail } from "@/types/api";

interface ApiErrorOptions {
  readonly status?: number;
  readonly requestId?: string;
  readonly cause?: unknown;
}

/**
 * Typed error raised by the API client. Wraps the structured error envelope
 * defined in Engineering Handbook part 20, preserving the error code, the
 * recoverability flag, the HTTP status, and the `X-Request-ID` correlation
 * header for diagnostics.
 */
export class ApiError extends Error {
  readonly code: string;
  readonly recoverable: boolean;
  readonly status: number | undefined;
  readonly requestId: string | undefined;

  constructor(detail: ApiErrorDetail, options: ApiErrorOptions = {}) {
    super(detail.message, { cause: options.cause });
    this.name = "ApiError";
    this.code = detail.code;
    this.recoverable = detail.recoverable;
    this.status = options.status;
    this.requestId = options.requestId;
  }
}
