/**
 * Settings page tests (part 21, Settings; ADR-0019). Covers the
 * hand-rolled tab bar: General renders by default, clicking a tab swaps
 * the visible panel, and `aria-selected` tracks the active tab. The
 * service layer is mocked so every tab's own query resolves without
 * hitting a transport. No jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SettingsPage } from "@/pages/settings-page";
import { getProviderHealth, listProviders } from "@/services/provider-service";
import { getSettings } from "@/services/settings-service";
import { getSystemInfo } from "@/services/backend-service";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

vi.mock("@/services/provider-service", () => ({
  listProviders: vi.fn(),
  getProviderHealth: vi.fn(),
  testProvider: vi.fn(),
}));

vi.mock("@/services/backend-service", () => ({
  getSystemInfo: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const listProvidersMock = vi.mocked(listProviders);
const getProviderHealthMock = vi.mocked(getProviderHealth);
const getSystemInfoMock = vi.mocked(getSystemInfo);

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SettingsPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  getSettingsMock.mockResolvedValue([]);
  listProvidersMock.mockResolvedValue([]);
  getProviderHealthMock.mockResolvedValue([]);
  getSystemInfoMock.mockResolvedValue({
    name: "KhmerDub Studio",
    version: "0.19.0",
    environment: "development",
    pythonVersion: "3.12.1",
    platform: "linux",
  });
});

afterEach(() => {
  cleanup();
});

describe("SettingsPage", () => {
  it("renders the six tabs with General active by default", () => {
    renderPage();

    const tabs = screen.getAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual([
      "General",
      "Appearance",
      "Providers",
      "Queue",
      "Rendering",
      "Advanced",
    ]);
    const general = screen.getByRole("tab", { name: "General" });
    expect(general.getAttribute("aria-selected")).toBe("true");
  });

  it("switches to the Appearance panel when its tab is clicked", async () => {
    renderPage();

    fireEvent.click(screen.getByRole("tab", { name: "Appearance" }));

    expect(
      screen.getByRole("tab", { name: "Appearance" }).getAttribute("aria-selected"),
    ).toBe("true");
    expect(
      screen.getByRole("tab", { name: "General" }).getAttribute("aria-selected"),
    ).toBe("false");
    expect(await screen.findByText("Theme")).not.toBeNull();
  });

  it("switches to the Advanced panel and back to General", async () => {
    renderPage();

    fireEvent.click(screen.getByRole("tab", { name: "Advanced" }));
    expect(await screen.findByRole("list", { name: "All settings" })).not.toBeNull();

    fireEvent.click(screen.getByRole("tab", { name: "General" }));
    expect(
      screen.getByRole("tab", { name: "General" }).getAttribute("aria-selected"),
    ).toBe("true");
    expect(screen.queryByRole("list", { name: "All settings" })).toBeNull();
  });
});
