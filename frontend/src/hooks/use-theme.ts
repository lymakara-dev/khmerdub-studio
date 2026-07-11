import { useLayoutEffect } from "react";

import { useSettings } from "@/hooks/use-settings";
import {
  DEFAULT_UI_THEME,
  UI_THEME_KEY,
  findSetting,
  type UiTheme,
} from "@/types/settings";

/**
 * Theme resolution (ADR-0019, "Frontend"): `ui_theme` is the one
 * whitelisted setting the renderer applies live (`requires_restart:
 * false`) as a `dark` class on `document.documentElement` — Tailwind's
 * `@custom-variant dark (&:is(.dark *))` convention (already wired in
 * `styles/globals.css`, no other CSS change needed). `system` resolves
 * against `window.matchMedia("(prefers-color-scheme: dark)")` and must
 * track OS-level changes live via that query's `change` event.
 *
 * Mounted once at the app root (`app/app.tsx`) so the theme applies
 * everywhere, not only while the Settings page is mounted. Reads the same
 * `useSettings` cache the Appearance tab's mutation invalidates, so
 * saving a new theme flips the class immediately without any extra
 * plumbing — no restart note for this one field, unlike every other
 * setting (ADR-0019).
 */

/** Resolve whether the effective theme choice renders dark right now. */
export function resolveIsDark(theme: UiTheme, prefersDark: boolean): boolean {
  if (theme === "system") {
    return prefersDark;
  }
  return theme === "dark";
}

function applyThemeClass(isDark: boolean): void {
  document.documentElement.classList.toggle("dark", isDark);
}

/**
 * Apply the effective `ui_theme` setting to the document root and keep it
 * live. Before the settings query resolves (or outside Electron, where it
 * may never find a stored override) the ADR-0019 pydantic default —
 * `system` — is used, so the very first paint already reflects the OS
 * preference instead of flashing light-then-dark (or vice versa) once the
 * real setting loads. `useLayoutEffect` (not `useEffect`) applies the
 * class synchronously after each commit, before the browser paints that
 * frame.
 */
export function useThemeEffect(): void {
  const settingsQuery = useSettings();
  const storedTheme = findSetting(settingsQuery.data, UI_THEME_KEY)?.value;
  const theme: UiTheme =
    storedTheme === "light" || storedTheme === "dark" || storedTheme === "system"
      ? storedTheme
      : DEFAULT_UI_THEME;

  useLayoutEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");

    const update = (): void => {
      applyThemeClass(resolveIsDark(theme, media.matches));
    };
    update();

    if (theme !== "system") {
      return undefined;
    }
    media.addEventListener("change", update);
    return () => {
      media.removeEventListener("change", update);
    };
  }, [theme]);
}
