/**
 * Renderer hook test (ADR-0006: jsdom + React Testing Library drive
 * renderer hook tests). The service layer is mocked; the test verifies
 * the TanStack Query wiring of `useBackendHealth`, including cancellation
 * signal forwarding and error propagation.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  BACKEND_HEALTH_QUERY_KEY,
  useBackendHealth,
} from "@/hooks/use-backend-health";
import { ApiError } from "@/services/api-error";
import { getBackendHealth } from "@/services/backend-service";

vi.mock("@/services/backend-service", () => ({
  getBackendHealth: vi.fn(),
}));

const getBackendHealthMock = vi.mocked(getBackendHealth);

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("useBackendHealth", () => {
  it("exposes the health payload fetched through the service layer", async () => {
    getBackendHealthMock.mockResolvedValue({ status: "ok", database: "ok" });

    const { result } = renderHook(() => useBackendHealth(), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual({ status: "ok", database: "ok" });
    // The query forwards TanStack Query's cancellation signal.
    expect(getBackendHealthMock).toHaveBeenCalledExactlyOnceWith(
      expect.any(AbortSignal),
    );
  });

  it("surfaces structured ApiError failures", async () => {
    getBackendHealthMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );

    const { result } = renderHook(() => useBackendHealth(), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    const error = result.current.error;
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("BACKEND_UNREACHABLE");
  });

  it("uses the stable backend health query key", () => {
    expect(BACKEND_HEALTH_QUERY_KEY).toEqual(["backend", "health"]);
  });
});
