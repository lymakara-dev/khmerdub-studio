/**
 * Renderer hook test (ADR-0006: jsdom + React Testing Library drive
 * renderer hook tests). The service layer is mocked; the test verifies
 * the TanStack Query wiring of `useBackendHealth`, including cancellation
 * signal forwarding and error propagation. Also covers
 * `useBackendConnectionEvents` (Phase 25 QA fix): the hook that wires the
 * previously-unconsumed `backend.connected` IPC event into a full cache
 * invalidation, mirroring `useQueueEvents`'s subscribe/invalidate/
 * unsubscribe shape in `use-queue.ts`.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  BACKEND_HEALTH_QUERY_KEY,
  useBackendConnectionEvents,
  useBackendHealth,
} from "@/hooks/use-backend-health";
import { ApiError } from "@/services/api-error";
import { getBackendHealth } from "@/services/backend-service";

import type { BackendStatus, KhmerDubApi, Unsubscribe } from "../../electron/ipc/contract";

vi.mock("@/services/backend-service", () => ({
  getBackendHealth: vi.fn(),
}));

const getBackendHealthMock = vi.mocked(getBackendHealth);

function createWrapper(): {
  wrapper: ({ children }: { readonly children: ReactNode }) => ReactNode;
  queryClient: QueryClient;
} {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  }
  return { wrapper: Wrapper, queryClient };
}

const runningStatus: BackendStatus = {
  state: "running",
  baseUrl: "http://127.0.0.1:8000",
};

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useBackendHealth", () => {
  it("exposes the health payload fetched through the service layer", async () => {
    getBackendHealthMock.mockResolvedValue({ status: "ok", database: "ok" });

    const { result } = renderHook(() => useBackendHealth(), {
      wrapper: createWrapper().wrapper,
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
      wrapper: createWrapper().wrapper,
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

describe("useBackendConnectionEvents", () => {
  function createConnectionApi(): {
    api: Partial<KhmerDubApi>;
    fireConnected: (status: BackendStatus) => void;
    unsubscribeSpy: ReturnType<typeof vi.fn>;
  } {
    let handler: ((status: BackendStatus) => void) | undefined;
    const unsubscribeSpy = vi.fn();
    const api: Partial<KhmerDubApi> = {
      onBackendConnected(listener): Unsubscribe {
        handler = listener;
        return unsubscribeSpy;
      },
    };
    return {
      api,
      fireConnected: (status) => handler?.(status),
      unsubscribeSpy,
    };
  }

  it("does nothing outside Electron (no preload API)", () => {
    const { wrapper } = createWrapper();

    expect(() =>
      renderHook(() => useBackendConnectionEvents(), { wrapper }),
    ).not.toThrow();
  });

  it("invalidates every cached query when the backend (re)connects", async () => {
    const { api, fireConnected } = createConnectionApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    renderHook(() => useBackendConnectionEvents(), { wrapper });
    fireConnected(runningStatus);

    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledExactlyOnceWith();
    });
  });

  it("unsubscribes on unmount", () => {
    const { api, unsubscribeSpy } = createConnectionApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper } = createWrapper();

    const { unmount } = renderHook(() => useBackendConnectionEvents(), {
      wrapper,
    });
    unmount();

    expect(unsubscribeSpy).toHaveBeenCalledOnce();
  });
});
