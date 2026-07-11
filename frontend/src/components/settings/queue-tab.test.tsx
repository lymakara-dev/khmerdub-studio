/**
 * Queue tab component tests (part 21, Settings; ADR-0019). Mocks the
 * settings service layer, drives the real `useSettings`/`useUpdateSettings`
 * hooks. All three fields are backend-consumed at queue-engine
 * construction time, so a restart note must always show. No jest-dom —
 * native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { QueueTab } from "@/components/settings/queue-tab";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

const queueSettings: Setting[] = [
  { key: "queue_max_retries", value: 3, source: "default", type: "int", requiresRestart: true },
  { key: "queue_ai_concurrency", value: 1, source: "default", type: "int", requiresRestart: true },
  { key: "queue_render_concurrency", value: 1, source: "default", type: "int", requiresRestart: true },
];

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <QueueTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("QueueTab", () => {
  it("prefills the three queue fields from the loaded settings and shows a restart note", async () => {
    getSettingsMock.mockResolvedValue(queueSettings);

    renderTab();

    const retries = (await screen.findByLabelText(
      "Maximum automatic retries",
    )) as HTMLInputElement;
    await waitFor(() => {
      expect(retries.value).toBe("3");
    });
    expect(
      (screen.getByLabelText("AI stage concurrency") as HTMLInputElement).value,
    ).toBe("1");
    expect(
      (screen.getByLabelText("Render stage concurrency") as HTMLInputElement).value,
    ).toBe("1");
    expect(screen.getByTestId("restart-note")).not.toBeNull();
  });

  it("saves the edited values as a PATCH-shaped patch", async () => {
    getSettingsMock.mockResolvedValue(queueSettings);
    updateSettingsMock.mockResolvedValue(queueSettings);

    renderTab();

    const retries = (await screen.findByLabelText(
      "Maximum automatic retries",
    )) as HTMLInputElement;
    // Wait for the field to prefill before editing it — otherwise the
    // load-sync effect can overwrite an edit that arrives before the
    // settings query resolves.
    await waitFor(() => {
      expect(retries.value).toBe("3");
    });
    fireEvent.change(retries, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
        queue_max_retries: 5,
        queue_ai_concurrency: 1,
        queue_render_concurrency: 1,
      });
    });
  });

  it("surfaces a save failure", async () => {
    getSettingsMock.mockResolvedValue(queueSettings);
    updateSettingsMock.mockRejectedValue(new Error("Could not save."));

    renderTab();

    await screen.findByLabelText("Maximum automatic retries");
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("alert")).not.toBeNull();
  });
});
