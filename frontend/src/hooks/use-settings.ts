import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

/**
 * Settings server state (handbook part 06, "State Management": server
 * state in TanStack Query; ADR-0019). The effective-settings list is the
 * single source of truth for every Settings tab (General excepted, which
 * reads `useSystemInfo` instead) and for the theme hook (`use-theme.ts`),
 * which reads the same cache to resolve `ui_theme` live.
 */

export const SETTINGS_QUERY_KEY = ["settings"] as const;

/** Query every whitelisted setting with its effective value and source. */
export function useSettings() {
  return useQuery({
    queryKey: SETTINGS_QUERY_KEY,
    queryFn: ({ signal }) => getSettings(signal),
  });
}

/**
 * Upsert a partial `{key: value | null}` map (ADR-0019). `null` resets a
 * key to its default/environment value. Invalidates the settings query on
 * success so every tab (and the theme hook) picks up the refreshed list —
 * `updateSettings` already returns it, but invalidating keeps this cache
 * consistent with `useJobs`'s posture in `use-queue.ts` rather than
 * hand-seeding the cache from the mutation response.
 */
export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation<
    Setting[],
    Error,
    Readonly<Record<string, boolean | number | string | null>>
  >({
    mutationFn: (patch) => updateSettings(patch),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: SETTINGS_QUERY_KEY });
    },
  });
}
