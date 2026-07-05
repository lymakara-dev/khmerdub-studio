import { apiGet } from "@/services/api-client";
import {
  backendHealthSchema,
  systemInfoSchema,
  type BackendHealth,
  type SystemInfo,
} from "@/types/backend";

/** Service functions for the backend foundation endpoints. */

/**
 * Health check timeout per handbook part 20 ("Timeouts", health: 5s).
 * Applies to the HTTP fallback path only; on the IPC path the Electron
 * main process enforces the same part 20 value (see electron/config.ts).
 */
export const HEALTH_TIMEOUT_MS = 5_000;

/** Fetch backend health from `GET /api/v1/health`. */
export function getBackendHealth(signal?: AbortSignal): Promise<BackendHealth> {
  return apiGet("/health", backendHealthSchema, {
    timeoutMs: HEALTH_TIMEOUT_MS,
    signal,
  });
}

/** Fetch backend runtime information from `GET /api/v1/system`. */
export function getSystemInfo(signal?: AbortSignal): Promise<SystemInfo> {
  return apiGet("/system", systemInfoSchema, { signal });
}
