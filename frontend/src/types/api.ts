import { z } from "zod";

/**
 * API envelope contracts per Engineering Handbook part 20
 * (API & IPC Specification, "Response Format").
 */

/** Structured error detail carried by the error envelope. */
export const apiErrorDetailSchema = z.object({
  code: z.string(),
  message: z.string(),
  recoverable: z.boolean(),
});

export type ApiErrorDetail = z.infer<typeof apiErrorDetailSchema>;

/** Failed API response: `{"success": false, "error": {...}}`. */
export const errorEnvelopeSchema = z.object({
  success: z.literal(false),
  error: apiErrorDetailSchema,
});

export type ErrorEnvelope = z.infer<typeof errorEnvelopeSchema>;

/**
 * Successful API response shape: `{"success": true, "data": {...}, "meta":
 * {...}}`. The `data` payload is validated separately against the endpoint
 * schema by the API client.
 */
export const successEnvelopeSchema = z.object({
  success: z.literal(true),
  data: z.unknown(),
  meta: z.record(z.string(), z.unknown()),
});

/** Successful API response carrying a typed payload. */
export interface SuccessEnvelope<TData> {
  readonly success: true;
  readonly data: TData;
  readonly meta: Readonly<Record<string, unknown>>;
}
