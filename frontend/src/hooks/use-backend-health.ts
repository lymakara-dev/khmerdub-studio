import { useQuery } from "@tanstack/react-query";

import { getBackendHealth } from "@/services/backend-service";

export const BACKEND_HEALTH_QUERY_KEY = ["backend", "health"] as const;

/** Query the backend health endpoint through the service layer. */
export function useBackendHealth() {
  return useQuery({
    queryKey: BACKEND_HEALTH_QUERY_KEY,
    queryFn: ({ signal }) => getBackendHealth(signal),
  });
}
