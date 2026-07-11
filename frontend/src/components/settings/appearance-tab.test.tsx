/**
 * Appearance tab component tests (part 21, Settings; ADR-0019). Mocks the
 * settings service layer, drives the real `useSettings`/`useUpdateSettings`
 * hooks. `ui_theme` has `requires_restart: false`, so this tab must show
 * no restart note and save immediately on selection (no explicit Save
 * button). No jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppearanceTab } from "@/components/settings/appearance-tab";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

function themeSetting(value: string): Setting {
  return {
    key: "ui_theme",
    value,
    source: "database",
    type: "str",
    requiresRestart: false,
  };
}

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AppearanceTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("AppearanceTab", () => {
  it("preselects the current theme and shows no restart note", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("dark")]);

    renderTab();

    const dark = (await screen.findByRole("radio", {
      name: "Dark",
    })) as HTMLInputElement;
    expect(dark.checked).toBe(true);
    expect(
      (screen.getByRole("radio", { name: "Light" }) as HTMLInputElement).checked,
    ).toBe(false);
    expect(screen.queryByTestId("restart-note")).toBeNull();
  });

  it("saves the new theme immediately when a different option is selected", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("system")]);
    updateSettingsMock.mockResolvedValue([themeSetting("light")]);

    renderTab();

    const light = await screen.findByRole("radio", { name: "Light" });
    fireEvent.click(light);

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
        ui_theme: "light",
      });
    });
  });

  it("does not save when the already-selected theme is clicked again", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("dark")]);

    renderTab();

    const dark = await screen.findByRole("radio", { name: "Dark" });
    fireEvent.click(dark);

    expect(updateSettingsMock).not.toHaveBeenCalled();
  });

  it("surfaces a save failure", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("system")]);
    updateSettingsMock.mockRejectedValue(new Error("Could not save."));

    renderTab();

    const light = await screen.findByRole("radio", { name: "Light" });
    fireEvent.click(light);

    expect(await screen.findByRole("alert")).not.toBeNull();
  });
});
