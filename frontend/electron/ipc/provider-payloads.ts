/**
 * Payload validation for the provider IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types; ADR-0019).
 *
 * Pure functions with no Electron dependency, mirroring the validation
 * style of `./project-payloads.ts`. Every rejection carries a
 * machine-readable kebab-case reason; reasons never include the offending
 * value.
 */

import type { ProviderTestPayload } from "./contract";

/** Outcome of one payload check: the typed value or a rejection reason. */
export type PayloadCheck<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: string };

function rejected<T>(reason: string): PayloadCheck<T> {
  return { ok: false, reason };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Validate the `backend:test-provider` payload (`[{ provider_id }]`).
 * Mirrors the backend's `ProviderTestRequest`: a non-blank string id,
 * unknown fields rejected (the API uses `extra="forbid"`). Provider ids
 * are stable slugs (`faster-whisper`, `pyannote`, `ollama`, `mms-tts`),
 * not UUIDs, so no format beyond "non-blank string" is enforced here — an
 * unrecognized id is a backend-side 404 `PROVIDER_NOT_FOUND`, not an IPC
 * rejection.
 */
export function checkTestProviderArgs(
  args: readonly unknown[],
): PayloadCheck<ProviderTestPayload> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  for (const key of Object.keys(candidate)) {
    if (key !== "provider_id") {
      return rejected("unexpected-field");
    }
  }
  const providerId = candidate["provider_id"];
  if (typeof providerId !== "string" || providerId.trim().length === 0) {
    return rejected("provider-id-invalid");
  }
  return { ok: true, value: { provider_id: providerId } };
}
