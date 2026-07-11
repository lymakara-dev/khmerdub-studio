import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getProviderHealth,
  listProviders,
  testProvider,
} from "@/services/provider-service";
import type { ProviderHealth } from "@/types/provider";

/**
 * Provider management server state (handbook part 06, "State Management";
 * ADR-0019). There is no `provider.health` push event — see
 * `provider-service.ts`'s note — so both health queries are plain
 * on-demand TanStack queries: the Providers tab fetches once on mount and
 * offers explicit "Refresh"/"Test" actions (`refetch`/`useTestProvider`)
 * rather than subscribing to anything.
 */

export const PROVIDERS_QUERY_KEY = ["providers"] as const;

export const PROVIDER_HEALTH_QUERY_KEY = ["providers", "health"] as const;

/** Query the four registered providers by category (metadata only). */
export function useProviders() {
  return useQuery({
    queryKey: PROVIDERS_QUERY_KEY,
    queryFn: ({ signal }) => listProviders(signal),
  });
}

/**
 * Query every provider's health, on demand. Refetch (e.g. a "Refresh"
 * button calling `query.refetch()`) is the only way this data updates —
 * there is no push channel to invalidate it automatically.
 */
export function useProviderHealth() {
  return useQuery({
    queryKey: PROVIDER_HEALTH_QUERY_KEY,
    queryFn: ({ signal }) => getProviderHealth(signal),
  });
}

/**
 * Run a health check on one provider by id ("Test" button per row).
 * Patches the cached all-providers health list in place with the fresh
 * result for that id, so a single test doesn't force a full re-check of
 * every provider.
 */
export function useTestProvider() {
  const queryClient = useQueryClient();
  return useMutation<ProviderHealth, Error, string>({
    mutationFn: (providerId) => testProvider(providerId),
    onSuccess: (result) => {
      queryClient.setQueryData<ProviderHealth[]>(
        PROVIDER_HEALTH_QUERY_KEY,
        (current) =>
          current?.map((health) => (health.id === result.id ? result : health)),
      );
    },
  });
}
