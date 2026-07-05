import { useQuery } from "@tanstack/react-query";

import { getSystemInfo } from "@/services/backend-service";

export const SYSTEM_INFO_QUERY_KEY = ["backend", "system"] as const;

/** Query backend runtime information through the service layer. */
export function useSystemInfo() {
  return useQuery({
    queryKey: SYSTEM_INFO_QUERY_KEY,
    queryFn: ({ signal }) => getSystemInfo(signal),
  });
}
