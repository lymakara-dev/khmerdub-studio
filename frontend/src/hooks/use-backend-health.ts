import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { getIpcApi } from "@/services/ipc-client";
import { getBackendHealth } from "@/services/backend-service";

export const BACKEND_HEALTH_QUERY_KEY = ["backend", "health"] as const;

/** Query the backend health endpoint through the service layer. */
export function useBackendHealth() {
  return useQuery({
    queryKey: BACKEND_HEALTH_QUERY_KEY,
    queryFn: ({ signal }) => getBackendHealth(signal),
  });
}

/**
 * Subscribe once to the `backend.connected` IPC event and invalidate the
 * entire query cache when it fires (Phase 25 QA fix).
 *
 * Every non-polling query in this app (`retry: 1`, `refetchOnWindowFocus:
 * false` per `query-client.ts`) can get permanently stuck in an error
 * state if it happens to fire during the brief window before the packaged
 * app's backend becomes healthy — reproduced live: the Dashboard's
 * "Recent projects"/"Queue activity" panels showed "backend could not be
 * reached" indefinitely after a real cold start, recovering only after a
 * manual Retry click, even though the backend had already become healthy
 * seconds earlier. `main.ts` already forwards this exact transition as
 * `backend.connected` (part 12/20) and it was already fully plumbed
 * through preload (`onBackendConnected`) — just never subscribed to
 * anywhere in the renderer. Mirrors `useQueueEvents`'s subscribe/
 * invalidate/unsubscribe shape (`use-queue.ts`), but invalidates
 * everything rather than one query family: a backend (re)connection means
 * every cached query's error state, not just one page's, is suspect.
 *
 * Outside Electron (no preload API) this is a no-op, exactly like the
 * other `on*` IPC subscriptions.
 */
export function useBackendConnectionEvents(): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    const api = getIpcApi();
    if (api === undefined) {
      return undefined;
    }

    const unsubscribe = api.onBackendConnected(() => {
      void queryClient.invalidateQueries();
    });

    return unsubscribe;
  }, [queryClient]);
}
