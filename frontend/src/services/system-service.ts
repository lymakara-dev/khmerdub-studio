import { apiGet } from "@/services/api-client";
import { systemMetricsSchema, type SystemMetrics } from "@/types/system";

/**
 * Service functions for the system metrics data plane
 * (`/api/v1/system/metrics`, handbook part 20; ADR-0020 WP-1/WP-3).
 * Mirrors `provider-service.ts`: goes through the transport-agnostic
 * `apiGet` helper, which routes over IPC inside Electron (see the
 * `ipc-client.ts` route table) and falls back to direct HTTP in a plain
 * browser or test.
 */

/**
 * Fetch the CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency
 * snapshot backing the Dashboard's system health panel. Callers poll this
 * (see `useSystemMetrics`) — there is no push event for this data
 * (ADR-0020: "Poll-based refresh, not a push event").
 */
export function getSystemMetrics(signal?: AbortSignal): Promise<SystemMetrics> {
  return apiGet("/system/metrics", systemMetricsSchema, { signal });
}
