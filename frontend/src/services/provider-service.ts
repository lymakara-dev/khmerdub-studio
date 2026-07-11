import { apiGet, apiPost } from "@/services/api-client";
import {
  providerHealthListSchema,
  providerHealthSchema,
  providerListSchema,
  type Provider,
  type ProviderHealth,
} from "@/types/provider";

/**
 * Service functions for the provider management data plane
 * (`/api/v1/providers`, handbook part 20; ADR-0019). Mirrors
 * `queue-service.ts`: every function goes through the transport-agnostic
 * `apiGet`/`apiPost` helpers, which route over IPC inside Electron (see
 * the `ipc-client.ts` route table) and fall back to direct HTTP in a
 * plain browser or test.
 *
 * There is no `provider.health` push event (see part 20's "IPC Events"
 * list, which names one but no phase's ADR ever committed to building
 * it — ADR-0019 designed provider health as on-demand REST/IPC only).
 * Callers refetch these queries explicitly (a "Refresh"/"Test" action),
 * never subscribe to a push channel.
 */

/** List the four registered providers by category (metadata only). */
export function listProviders(signal?: AbortSignal): Promise<Provider[]> {
  return apiGet("/providers", providerListSchema, { signal });
}

/** Run a health check on every registered provider, on demand. */
export function getProviderHealth(
  signal?: AbortSignal,
): Promise<ProviderHealth[]> {
  return apiGet("/providers/health", providerHealthListSchema, { signal });
}

/**
 * Run a health check on one provider by id, on demand. 404
 * `PROVIDER_NOT_FOUND` for an unknown id.
 */
export function testProvider(
  providerId: string,
  signal?: AbortSignal,
): Promise<ProviderHealth> {
  return apiPost(
    "/providers/test",
    { provider_id: providerId },
    providerHealthSchema,
    { signal },
  );
}
