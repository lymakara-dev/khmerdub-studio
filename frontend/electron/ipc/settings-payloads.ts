/**
 * Payload validation for the settings IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types; ADR-0019).
 *
 * Pure functions with no Electron dependency, mirroring the validation
 * style of `./project-payloads.ts`. Every rejection carries a
 * machine-readable kebab-case reason; reasons never include the offending
 * key or value.
 *
 * The whitelist of settable keys (`backend/app/config/settings_registry.py`)
 * is enforced backend-side (422 `UNKNOWN_SETTING_KEY`/
 * `INVALID_SETTING_VALUE`) — duplicating it here would be a second source
 * of truth that drifts. This layer validates only what part 12 asks of
 * every IPC payload: shape and value *types* (`boolean | number | string |
 * null`), reconstructing the payload key by key so nothing else reaches
 * the backend.
 */

import type { SettingsUpdatePayload } from "./contract";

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
 * Validate the `settings:update` payload (`[{ key: value | null, ... }]`):
 * a non-empty plain object whose every value is a `boolean`, `number`,
 * `string`, or `null` (a reset). Keys are not whitelisted here — the
 * backend's PATCH /settings owns that validation and rejects unknown keys
 * atomically (422 `UNKNOWN_SETTING_KEY`).
 */
export function checkUpdateSettingsArgs(
  args: readonly unknown[],
): PayloadCheck<SettingsUpdatePayload> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  const entries = Object.entries(candidate);
  if (entries.length === 0) {
    return rejected("payload-empty");
  }
  const payload: Record<string, boolean | number | string | null> = {};
  for (const [key, value] of entries) {
    if (key.trim().length === 0) {
      return rejected("key-invalid");
    }
    if (
      value !== null &&
      typeof value !== "boolean" &&
      typeof value !== "number" &&
      typeof value !== "string"
    ) {
      return rejected("value-invalid");
    }
    payload[key] = value;
  }
  return { ok: true, value: payload };
}
