/**
 * Provider management state hook tests (ADR-0006: jsdom + React Testing
 * Library; ADR-0019). Covers `useProviders`/`useProviderHealth` (both
 * plain on-demand queries — there is no `provider.health` push event to
 * subscribe to, see `provider-service.ts`) and `useTestProvider` (patches
 * the cached health list in place with the fresh result for one id).
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  PROVIDER_HEALTH_QUERY_KEY,
  useProviderHealth,
  useProviders,
  useTestProvider,
} from "@/hooks/use-providers";
import { ApiError } from "@/services/api-error";
import {
  getProviderHealth,
  listProviders,
  testProvider,
} from "@/services/provider-service";
import type { Provider, ProviderHealth } from "@/types/provider";

vi.mock("@/services/provider-service", () => ({
  listProviders: vi.fn(),
  getProviderHealth: vi.fn(),
  testProvider: vi.fn(),
}));

const listProvidersMock = vi.mocked(listProviders);
const getProviderHealthMock = vi.mocked(getProviderHealth);
const testProviderMock = vi.mocked(testProvider);

const providers: Provider[] = [
  { id: "faster-whisper", name: "Faster-Whisper", category: "speech" },
  { id: "pyannote", name: "Pyannote", category: "diarization" },
  { id: "ollama", name: "Ollama", category: "translation" },
  { id: "mms-tts", name: "MMS-TTS", category: "tts" },
];

function health(overrides: Partial<ProviderHealth> = {}): ProviderHealth {
  return {
    id: "faster-whisper",
    name: "Faster-Whisper",
    category: "speech",
    status: "ok",
    version: "1.0.0",
    model: "medium",
    modelLoaded: false,
    ...overrides,
  };
}

function createWrapper(): {
  wrapper: ({ children }: { readonly children: ReactNode }) => ReactNode;
  queryClient: QueryClient;
} {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  }
  return { wrapper: Wrapper, queryClient };
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("useProviders", () => {
  it("fetches the four registered providers through the service layer", async () => {
    listProvidersMock.mockResolvedValue(providers);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProviders(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(providers);
    expect(listProvidersMock).toHaveBeenCalledOnce();
  });
});

describe("useProviderHealth", () => {
  it("fetches health for all four providers", async () => {
    getProviderHealthMock.mockResolvedValue([health()]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProviderHealth(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([health()]);
  });

  it("does not refetch on its own — only an explicit refetch call re-fetches", async () => {
    getProviderHealthMock.mockResolvedValue([health()]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useProviderHealth(), { wrapper });
    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(getProviderHealthMock).toHaveBeenCalledOnce();

    getProviderHealthMock.mockResolvedValue([health({ status: "unavailable" })]);
    // Assert on the settled `refetch()` return value rather than the
    // hook's `result.current` snapshot: TanStack Query v5's tracked-field
    // re-render optimization does not reliably propagate a second update
    // back into `renderHook`'s `result.current` in this environment, but
    // the resolved refetch promise itself always carries the fresh query
    // result, which is what this test cares about.
    const refetched = await result.current.refetch();

    expect(getProviderHealthMock).toHaveBeenCalledTimes(2);
    expect(refetched.data).toEqual([health({ status: "unavailable" })]);
  });
});

describe("useTestProvider", () => {
  it("patches the cached health list in place with the fresh result", async () => {
    getProviderHealthMock.mockResolvedValue([
      health({ id: "faster-whisper", status: "ok" }),
      health({ id: "pyannote", name: "Pyannote", category: "diarization" }),
    ]);
    testProviderMock.mockResolvedValue(
      health({ id: "faster-whisper", status: "unavailable" }),
    );
    const { wrapper, queryClient } = createWrapper();

    const healthHook = renderHook(() => useProviderHealth(), { wrapper });
    await waitFor(() => {
      expect(healthHook.result.current.isSuccess).toBe(true);
    });

    const { result } = renderHook(() => useTestProvider(), { wrapper });
    result.current.mutate("faster-whisper");

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(testProviderMock).toHaveBeenCalledExactlyOnceWith("faster-whisper");
    const cached = queryClient.getQueryData(PROVIDER_HEALTH_QUERY_KEY);
    expect(cached).toEqual([
      health({ id: "faster-whisper", status: "unavailable" }),
      health({ id: "pyannote", name: "Pyannote", category: "diarization" }),
    ]);
  });

  it("surfaces a 404 PROVIDER_NOT_FOUND failure as an ApiError", async () => {
    testProviderMock.mockRejectedValue(
      new ApiError({
        code: "PROVIDER_NOT_FOUND",
        message: "No provider registered with id 'bogus'.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useTestProvider(), { wrapper });
    result.current.mutate("bogus");

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("PROVIDER_NOT_FOUND");
  });
});
