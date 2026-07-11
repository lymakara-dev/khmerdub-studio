import { useSettings, useUpdateSettings } from "@/hooks/use-settings";
import {
  DEFAULT_UI_THEME,
  UI_THEME_KEY,
  UI_THEMES,
  findSetting,
  type UiTheme,
} from "@/types/settings";

const THEME_LABELS: Readonly<Record<UiTheme, string>> = {
  light: "Light",
  dark: "Dark",
  system: "Match system",
};

/**
 * Appearance tab (part 21, Settings): the theme picker. `ui_theme` is the
 * one whitelisted setting with `requires_restart: false` (ADR-0019), so
 * there is no restart note here and no explicit "Save" button — selecting
 * a theme saves immediately, and `use-theme.ts`'s app-root hook (reading
 * the same `useSettings` cache this mutation invalidates) flips the
 * `dark` class right away.
 */
export function AppearanceTab() {
  const settingsQuery = useSettings();
  const updateSettings = useUpdateSettings();

  if (settingsQuery.isPending) {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Loading appearance settings…
      </p>
    );
  }

  if (settingsQuery.isError) {
    return (
      <p className="text-sm text-destructive" role="alert">
        Appearance settings could not be loaded. {settingsQuery.error.message}
      </p>
    );
  }

  const currentTheme =
    (findSetting(settingsQuery.data, UI_THEME_KEY)?.value as UiTheme | undefined) ??
    DEFAULT_UI_THEME;

  const handleSelect = (theme: UiTheme): void => {
    if (theme === currentTheme) {
      return;
    }
    updateSettings.mutate({ [UI_THEME_KEY]: theme });
  };

  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-2 text-sm font-medium">Theme</legend>
      <div className="flex flex-col gap-2">
        {UI_THEMES.map((theme) => (
          <label key={theme} className="flex w-fit items-center gap-2 text-sm">
            <input
              type="radio"
              name="ui-theme"
              checked={currentTheme === theme}
              disabled={updateSettings.isPending}
              onChange={() => {
                handleSelect(theme);
              }}
              aria-label={THEME_LABELS[theme]}
            />
            {THEME_LABELS[theme]}
          </label>
        ))}
      </div>
      {updateSettings.isError && (
        <p className="text-sm text-destructive" role="alert">
          {updateSettings.error.message}
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        Applies immediately — no restart needed.
      </p>
    </fieldset>
  );
}
