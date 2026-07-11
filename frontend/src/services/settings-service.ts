import { apiGet, apiPatch } from "@/services/api-client";
import { settingListSchema, type Setting } from "@/types/settings";

/**
 * Service functions for the settings data plane (`/api/v1/settings`,
 * handbook part 20; ADR-0019). Mirrors `queue-service.ts`: every function
 * goes through the transport-agnostic `apiGet`/`apiPatch` helpers, which
 * route over IPC inside Electron (see the `ipc-client.ts` route table)
 * and fall back to direct HTTP in a plain browser or test.
 */

/** List every whitelisted setting with its effective value and source. */
export function getSettings(signal?: AbortSignal): Promise<Setting[]> {
  return apiGet("/settings", settingListSchema, { signal });
}

/**
 * Upsert a partial `{key: value | null}` map (ADR-0019). `null` resets a
 * key to its default/environment value. The backend applies the patch
 * atomically — an unknown key or type-invalid value rejects the whole
 * request (422 `UNKNOWN_SETTING_KEY`/`INVALID_SETTING_VALUE`) and stores
 * nothing. Returns the refreshed effective settings list.
 */
export function updateSettings(
  patch: Readonly<Record<string, boolean | number | string | null>>,
  signal?: AbortSignal,
): Promise<Setting[]> {
  return apiPatch("/settings", patch, settingListSchema, { signal });
}
