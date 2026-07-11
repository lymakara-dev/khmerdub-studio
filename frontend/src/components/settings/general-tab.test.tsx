/**
 * General tab component tests (part 21, Settings). Mocks the backend
 * service layer, drives the real `useSystemInfo` hook and TanStack Query.
 * No jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { GeneralTab } from "@/components/settings/general-tab";
import { ApiError } from "@/services/api-error";
import { getSystemInfo } from "@/services/backend-service";
import type { SystemInfo } from "@/types/backend";

vi.mock("@/services/backend-service", () => ({
  getSystemInfo: vi.fn(),
}));

const getSystemInfoMock = vi.mocked(getSystemInfo);

const systemInfo: SystemInfo = {
  name: "KhmerDub Studio",
  version: "0.19.0",
  environment: "development",
  pythonVersion: "3.12.1",
  platform: "linux",
};

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <GeneralTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("GeneralTab", () => {
  it("shows a loading state before the system info resolves", () => {
    getSystemInfoMock.mockReturnValue(new Promise(() => undefined));

    renderTab();

    expect(screen.getByRole("status").textContent).toContain("Loading");
  });

  it("renders every system info field once loaded", async () => {
    getSystemInfoMock.mockResolvedValue(systemInfo);

    renderTab();

    await waitFor(() => {
      expect(screen.getByText("KhmerDub Studio")).not.toBeNull();
    });
    expect(screen.getByText("0.19.0")).not.toBeNull();
    expect(screen.getByText("development")).not.toBeNull();
    expect(screen.getByText("3.12.1")).not.toBeNull();
    expect(screen.getByText("linux")).not.toBeNull();
  });

  it("surfaces a load failure", async () => {
    getSystemInfoMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );

    renderTab();

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain(
        "The backend could not be reached.",
      );
    });
  });
});
