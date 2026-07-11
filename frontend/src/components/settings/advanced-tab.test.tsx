/**
 * Advanced tab component tests (part 21, Settings; ADR-0019). Mocks the
 * settings service layer, drives the real `useSettings`/`useUpdateSettings`
 * hooks. Covers the raw key/value/source/type list, per-row restart
 * notes, and the reset-to-default control (`PATCH {key: null}`). No
 * jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AdvancedTab } from "@/components/settings/advanced-tab";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

const settings: Setting[] = [
  {
    key: "queue_max_retries",
    value: 5,
    source: "database",
    type: "int",
    requiresRestart: true,
  },
  {
    key: "ui_theme",
    value: "system",
    source: "default",
    type: "str",
    requiresRestart: false,
  },
];

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AdvancedTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("AdvancedTab", () => {
  it("lists every whitelisted setting with its key, value, source, and type", async () => {
    getSettingsMock.mockResolvedValue(settings);

    renderTab();

    const list = await screen.findByRole("list", { name: "All settings" });
    expect(list.textContent).toContain("queue_max_retries");
    expect(list.textContent).toContain("value: 5");
    expect(list.textContent).toContain("source: database");
    expect(list.textContent).toContain("type: int");
    expect(list.textContent).toContain("ui_theme");
  });

  it("shows a restart note only for the restart-gated row", async () => {
    getSettingsMock.mockResolvedValue(settings);

    renderTab();

    await screen.findByRole("list", { name: "All settings" });
    // Only queue_max_retries (requiresRestart: true) gets a note;
    // ui_theme (requiresRestart: false) does not.
    expect(screen.getAllByTestId("restart-note")).toHaveLength(1);
  });

  it("disables reset for a setting already at its default", async () => {
    getSettingsMock.mockResolvedValue(settings);

    renderTab();

    await screen.findByRole("list", { name: "All settings" });
    const buttons = screen.getAllByRole("button", { name: "Reset to default" });
    // settings[0] (database source) is resettable; settings[1] (default
    // source) is already at default.
    expect((buttons[0] as HTMLButtonElement).disabled).toBe(false);
    expect((buttons[1] as HTMLButtonElement).disabled).toBe(true);
  });

  it("resets a setting with PATCH {key: null}", async () => {
    getSettingsMock.mockResolvedValue(settings);
    updateSettingsMock.mockResolvedValue([
      { ...settings[0]!, value: 3, source: "default" },
      settings[1]!,
    ]);

    renderTab();

    await screen.findByRole("list", { name: "All settings" });
    const buttons = screen.getAllByRole("button", { name: "Reset to default" });
    fireEvent.click(buttons[0]!);

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
        queue_max_retries: null,
      });
    });
  });

  it("surfaces a reset failure", async () => {
    getSettingsMock.mockResolvedValue(settings);
    updateSettingsMock.mockRejectedValue(new Error("Could not reset."));

    renderTab();

    await screen.findByRole("list", { name: "All settings" });
    const buttons = screen.getAllByRole("button", { name: "Reset to default" });
    fireEvent.click(buttons[0]!);

    expect(await screen.findByRole("alert")).not.toBeNull();
  });
});
