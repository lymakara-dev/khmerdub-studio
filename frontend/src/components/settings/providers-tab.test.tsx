/**
 * Providers tab component tests (part 21, Settings; ADR-0019). Mocks the
 * provider and settings service layers, drives the real hooks. Covers
 * the four-provider list with health merged by id, the "Test" and
 * "Refresh health" actions (both on-demand — there is no
 * `provider.health` push event, per `provider-service.ts`), and the
 * model/device field save flow. No jest-dom — native DOM assertions only.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProvidersTab } from "@/components/settings/providers-tab";
import {
  getProviderHealth,
  listProviders,
  testProvider,
} from "@/services/provider-service";
import { getSettings, updateSettings } from "@/services/settings-service";
import type { Provider, ProviderHealth } from "@/types/provider";
import type { Setting } from "@/types/settings";

vi.mock("@/services/provider-service", () => ({
  listProviders: vi.fn(),
  getProviderHealth: vi.fn(),
  testProvider: vi.fn(),
}));

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}));

const listProvidersMock = vi.mocked(listProviders);
const getProviderHealthMock = vi.mocked(getProviderHealth);
const testProviderMock = vi.mocked(testProvider);
const getSettingsMock = vi.mocked(getSettings);
const updateSettingsMock = vi.mocked(updateSettings);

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
    modelLoaded: true,
    ...overrides,
  };
}

const providerFieldSettings: Setting[] = [
  { key: "whisper_model", value: "medium", source: "default", type: "str", requiresRestart: true },
  { key: "whisper_device", value: "cuda", source: "default", type: "str", requiresRestart: true },
  { key: "ollama_host", value: "http://localhost:11434", source: "default", type: "str", requiresRestart: true },
  { key: "ollama_translation_model", value: "aya", source: "default", type: "str", requiresRestart: true },
  { key: "ollama_refinement_model", value: "aya", source: "default", type: "str", requiresRestart: true },
  { key: "mms_tts_model", value: "facebook/mms-tts-khm", source: "default", type: "str", requiresRestart: true },
  { key: "mms_tts_device", value: "cpu", source: "default", type: "str", requiresRestart: true },
];

function renderTab() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ProvidersTab />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  listProvidersMock.mockResolvedValue(providers);
  getProviderHealthMock.mockResolvedValue([health()]);
  getSettingsMock.mockResolvedValue(providerFieldSettings);
});

afterEach(() => {
  cleanup();
});

describe("ProvidersTab", () => {
  it("lists the four providers merged with health by id", async () => {
    renderTab();

    const list = await screen.findByRole("list", { name: "Registered providers" });
    expect(list.textContent).toContain("Faster-Whisper");
    expect(list.textContent).toContain("Pyannote");
    expect(list.textContent).toContain("Ollama");
    expect(list.textContent).toContain("MMS-TTS");
    // Only faster-whisper has a health entry in this fixture.
    expect(list.textContent).toContain("Status: ok");
  });

  it("tests one provider by id", async () => {
    testProviderMock.mockResolvedValue(health({ status: "unavailable" }));

    renderTab();

    await screen.findByRole("list", { name: "Registered providers" });
    const testButtons = screen.getAllByRole("button", { name: "Test" });
    fireEvent.click(testButtons[0]!);

    await waitFor(() => {
      expect(testProviderMock).toHaveBeenCalledExactlyOnceWith("faster-whisper");
    });
  });

  it("refreshes health for all providers on demand", async () => {
    renderTab();

    await screen.findByRole("list", { name: "Registered providers" });
    expect(getProviderHealthMock).toHaveBeenCalledOnce();

    fireEvent.click(screen.getByRole("button", { name: "Refresh health" }));

    await waitFor(() => {
      expect(getProviderHealthMock).toHaveBeenCalledTimes(2);
    });
  });

  it("prefills the seven provider model/device fields and shows a restart note", async () => {
    renderTab();

    const model = (await screen.findByLabelText(
      "Whisper model",
    )) as HTMLInputElement;
    await waitFor(() => {
      expect(model.value).toBe("medium");
    });
    expect(
      (screen.getByLabelText("Ollama host") as HTMLInputElement).value,
    ).toBe("http://localhost:11434");
    expect(screen.getByTestId("restart-note")).not.toBeNull();
  });

  it("saves the edited model/device fields", async () => {
    updateSettingsMock.mockResolvedValue(providerFieldSettings);

    renderTab();

    const model = (await screen.findByLabelText(
      "Whisper model",
    )) as HTMLInputElement;
    // Wait for the field to prefill from the loaded setting before editing
    // it — otherwise the load-sync effect can overwrite an edit that
    // arrives before the settings query resolves.
    await waitFor(() => {
      expect(model.value).toBe("medium");
    });
    fireEvent.change(model, { target: { value: "large-v3" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(updateSettingsMock).toHaveBeenCalledExactlyOnceWith({
        whisper_model: "large-v3",
        whisper_device: "cuda",
        ollama_host: "http://localhost:11434",
        ollama_translation_model: "aya",
        ollama_refinement_model: "aya",
        mms_tts_model: "facebook/mms-tts-khm",
        mms_tts_device: "cpu",
      });
    });
  });

  it("surfaces a test failure", async () => {
    testProviderMock.mockRejectedValue(new Error("Provider unavailable."));

    renderTab();

    await screen.findByRole("list", { name: "Registered providers" });
    fireEvent.click(screen.getAllByRole("button", { name: "Test" })[0]!);

    expect(await screen.findByRole("alert")).not.toBeNull();
  });
});
