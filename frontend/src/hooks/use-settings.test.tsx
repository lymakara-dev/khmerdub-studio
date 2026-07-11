/**
 * Settings state hook tests (ADR-0006: jsdom + React Testing Library;
 * ADR-0019). Covers `useSettings` (server state) and `useUpdateSettings`
 * (invalidates the settings query on success so every tab, and the theme
 * hook, pick up the refreshed list).
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  SETTINGS_QUERY_KEY,
  useSettings,
  useUpdateSettings,
} from "@/hooks/use-settings";
import { ApiError } from "@/services/api-error";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

const setting: Setting = {
  key: "queue_max_retries",
  value: 3,
  source: "default",
  type: "int",
  requiresRestart: true,
};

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
  vi.unstubAllGlobals();
});

describe("useSettings", () => {
  it("fetches the effective settings list through the service layer", async () => {
    getSettingsMock.mockResolvedValue([setting]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useSettings(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([setting]);
    expect(getSettingsMock).toHaveBeenCalledOnce();
  });

  it("surfaces a service failure as an ApiError", async () => {
    getSettingsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useSettings(), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("useUpdateSettings", () => {
  it("submits the patch and invalidates the settings query on success", async () => {
    getSettingsMock.mockResolvedValue([setting]);
    updateSettingsMock.mockResolvedValue([{ ...setting, value: 5 }]);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const settingsHook = renderHook(() => useSettings(), { wrapper });
    await waitFor(() => {
      expect(settingsHook.result.current.isSuccess).toBe(true);
    });

    const { result } = renderHook(() => useUpdateSettings(), { wrapper });
    result.current.mutate({ queue_max_retries: 5 });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
      queue_max_retries: 5,
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: SETTINGS_QUERY_KEY });
  });

  it("surfaces a mutation failure as an ApiError", async () => {
    updateSettingsMock.mockRejectedValue(
      new ApiError({
        code: "UNKNOWN_SETTING_KEY",
        message: "Unknown setting key: bogus_key.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useUpdateSettings(), { wrapper });
    result.current.mutate({ bogus_key: 1 });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("UNKNOWN_SETTING_KEY");
  });
});
