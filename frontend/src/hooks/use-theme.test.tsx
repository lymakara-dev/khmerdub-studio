/**
 * Theme resolution hook tests (ADR-0006: jsdom + React Testing Library;
 * ADR-0019). Covers the pure `resolveIsDark` resolution function and the
 * `useThemeEffect` hook: applying the `dark` class for each explicit
 * theme, resolving `system` both ways against a mocked
 * `window.matchMedia`, reacting live to a mocked `change` event, and
 * defaulting to the OS preference before the settings query resolves (so
 * the very first paint doesn't flash the wrong theme).
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { resolveIsDark, useThemeEffect } from "@/hooks/use-theme";
import { getSettings } from "@/services/settings-service";
import type { Setting } from "@/types/settings";

vi.mock("@/services/settings-service", () => ({
  getSettings: vi.fn(),
}));

const getSettingsMock = vi.mocked(getSettings);

function themeSetting(value: string): Setting {
  return {
    key: "ui_theme",
    value,
    source: "database",
    type: "str",
    requiresRestart: false,
  };
}

/** Minimal fake `MediaQueryList` supporting the one event this hook uses. */
class FakeMediaQueryList {
  matches: boolean;
  private readonly listeners = new Set<() => void>();

  constructor(matches: boolean) {
    this.matches = matches;
  }

  addEventListener(_type: "change", listener: () => void): void {
    this.listeners.add(listener);
  }

  removeEventListener(_type: "change", listener: () => void): void {
    this.listeners.delete(listener);
  }

  /** Test helper: simulate the OS preference changing. */
  setMatches(value: boolean): void {
    this.matches = value;
    for (const listener of this.listeners) {
      listener();
    }
  }
}

let mediaQueryList: FakeMediaQueryList;

function ThemeProbe() {
  useThemeEffect();
  return null;
}

function renderTheme(): void {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ThemeProbe />
    </QueryClientProvider>,
  );
}

function isDarkApplied(): boolean {
  return document.documentElement.classList.contains("dark");
}

beforeEach(() => {
  vi.clearAllMocks();
  document.documentElement.classList.remove("dark");
  mediaQueryList = new FakeMediaQueryList(false);
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation(() => mediaQueryList),
  );
});

afterEach(() => {
  cleanup();
  document.documentElement.classList.remove("dark");
  vi.unstubAllGlobals();
});

describe("resolveIsDark", () => {
  it("light theme is never dark, regardless of the OS preference", () => {
    expect(resolveIsDark("light", true)).toBe(false);
    expect(resolveIsDark("light", false)).toBe(false);
  });

  it("dark theme is always dark, regardless of the OS preference", () => {
    expect(resolveIsDark("dark", true)).toBe(true);
    expect(resolveIsDark("dark", false)).toBe(true);
  });

  it("system theme follows the OS preference", () => {
    expect(resolveIsDark("system", true)).toBe(true);
    expect(resolveIsDark("system", false)).toBe(false);
  });
});

describe("useThemeEffect", () => {
  it("resolves the OS preference before the settings query loads (no flash of the wrong theme)", () => {
    mediaQueryList.matches = true;
    getSettingsMock.mockReturnValue(new Promise(() => undefined));

    renderTheme();

    // The layout effect runs synchronously on mount, before the pending
    // settings query resolves, applying the ADR-0019 default (`system`).
    expect(isDarkApplied()).toBe(true);
  });

  it("applies the dark class for an explicit dark theme", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("dark")]);

    renderTheme();

    await waitFor(() => {
      expect(isDarkApplied()).toBe(true);
    });
  });

  it("removes the dark class for an explicit light theme, even if the OS prefers dark", async () => {
    mediaQueryList.matches = true;
    getSettingsMock.mockResolvedValue([themeSetting("light")]);

    renderTheme();

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalled();
    });
    await waitFor(() => {
      expect(isDarkApplied()).toBe(false);
    });
  });

  it("resolves system against a dark OS preference", async () => {
    mediaQueryList.matches = true;
    getSettingsMock.mockResolvedValue([themeSetting("system")]);

    renderTheme();

    await waitFor(() => {
      expect(isDarkApplied()).toBe(true);
    });
  });

  it("resolves system against a light OS preference", async () => {
    mediaQueryList.matches = false;
    getSettingsMock.mockResolvedValue([themeSetting("system")]);

    renderTheme();

    await waitFor(() => {
      expect(getSettingsMock).toHaveBeenCalled();
    });
    await waitFor(() => {
      expect(isDarkApplied()).toBe(false);
    });
  });

  it("reacts live to an OS preference change while the theme is system", async () => {
    mediaQueryList.matches = false;
    getSettingsMock.mockResolvedValue([themeSetting("system")]);

    renderTheme();

    await waitFor(() => {
      expect(isDarkApplied()).toBe(false);
    });

    mediaQueryList.setMatches(true);

    expect(isDarkApplied()).toBe(true);
  });

  it("does not react to OS preference changes once an explicit theme is stored", async () => {
    getSettingsMock.mockResolvedValue([themeSetting("dark")]);

    renderTheme();

    await waitFor(() => {
      expect(isDarkApplied()).toBe(true);
    });

    // Flipping the OS preference must not un-set the explicit dark theme.
    mediaQueryList.setMatches(false);

    expect(isDarkApplied()).toBe(true);
  });
});
