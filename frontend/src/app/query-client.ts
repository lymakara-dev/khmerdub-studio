import { QueryClient } from "@tanstack/react-query";

/**
 * Shared TanStack Query client for server state (Engineering Handbook part
 * 06, "State Management"). Desktop-oriented defaults: no window-focus
 * refetching, a single retry, and a modest stale time.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});
