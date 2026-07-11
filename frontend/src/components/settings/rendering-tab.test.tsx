/**
 * Rendering tab component tests (part 21, Settings; ADR-0017/ADR-0019).
 * Mocks the settings service layer, drives the real `useSettings`/
 * `useUpdateSettings` hooks. No jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RenderingTab } from "@/components/settings/rendering-tab";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

function preserveSetting(value: boolean): Setting {
  return {
    key: "preserve_intermediate_media",
    value,
    source: "default",
    type: "bool",
    requiresRestart: true,
  };
}

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <RenderingTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("RenderingTab", () => {
  it("prefills the checkbox from the loaded setting and shows a restart note", async () => {
    getSettingsMock.mockResolvedValue([preserveSetting(true)]);

    renderTab();

    const checkbox = (await screen.findByRole("checkbox", {
      name: "Preserve intermediate media files",
    })) as HTMLInputElement;
    await waitFor(() => {
      expect(checkbox.checked).toBe(true);
    });
    expect(screen.getByTestId("restart-note")).not.toBeNull();
    expect(screen.getByText(/not yet configurable here/)).not.toBeNull();
  });

  it("toggles and saves the boolean value", async () => {
    getSettingsMock.mockResolvedValue([preserveSetting(false)]);
    updateSettingsMock.mockResolvedValue([preserveSetting(true)]);

    renderTab();

    const checkbox = (await screen.findByRole("checkbox", {
      name: "Preserve intermediate media files",
    })) as HTMLInputElement;
    // Wait for the load-sync effect to settle before toggling — otherwise
    // an edit that arrives before the settings query resolves can be
    // overwritten once it does.
    await waitFor(() => {
      expect(checkbox.checked).toBe(false);
    });
    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
        preserve_intermediate_media: true,
      });
    });
  });

  it("surfaces a save failure", async () => {
    getSettingsMock.mockResolvedValue([preserveSetting(false)]);
    updateSettingsMock.mockRejectedValue(new Error("Could not save."));

    renderTab();

    await screen.findByRole("checkbox", {
      name: "Preserve intermediate media files",
    });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("alert")).not.toBeNull();
  });
});
