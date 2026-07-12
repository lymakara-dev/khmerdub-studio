import { useQuery } from "@tanstack/react-query";

import { getSystemMetrics } from "@/services/system-service";

/**
 * Poll interval for the Dashboard's system health panel (ADR-0020 WP-3
 * decision: "Poll-based refresh, not a push event — a dashboard refresh
 * interval is a simpler, sufficient fit" — no ADR has ever committed to a
 * push channel for this class of on-demand data, mirroring Phase 19's
 * provider-health precedent). CPU/RAM/disk/GPU/queue figures for a
 * desktop app's own resource dashboard drift slowly enough that a
 * sub-second or real-time refresh would be wasted IPC/backend work; five
 * seconds keeps the panel feeling current without it. Not part of
 * `ShellConfig` — it is the renderer's own refetch policy, not one of the
 * backend's request/timeout values.
 */
export const SYSTEM_METRICS_REFETCH_INTERVAL_MS = 5_000;

export const SYSTEM_METRICS_QUERY_KEY = ["system", "metrics"] as const;

/**
 * Poll `GET /api/v1/system/metrics` on a fixed interval (handbook part 06,
 * "State Management": server state in TanStack Query). This is the first
 * poll-based hook in this codebase — every other hook is on-demand/
 * refetch-only, because every other query either has a push event to
 * subscribe to (the ADR-0008 queue events) or is refreshed by an explicit
 * user action (e.g. provider health's "Test"/"Refresh"). System metrics
 * have neither, so `refetchInterval` is the mechanism here. TanStack
 * Query's default `refetchIntervalInBackground: false` still pauses
 * polling while the window is unfocused, matching the rest of the app's
 * "no background work the user can't see" posture.
 */
export function useSystemMetrics() {
  return useQuery({
    queryKey: SYSTEM_METRICS_QUERY_KEY,
    queryFn: ({ signal }) => getSystemMetrics(signal),
    refetchInterval: SYSTEM_METRICS_REFETCH_INTERVAL_MS,
  });
}
