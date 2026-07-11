import { z } from "zod";

/**
 * Payload schemas for the settings endpoints (`GET/PATCH /api/v1/settings`,
 * handbook part 20; ADR-0019). Wire fields use the backend's snake_case
 * names; the schema maps them to camelCase for the frontend, following the
 * `jobSchema` convention in `types/queue.ts`.
 */

/** Where a setting's effective value came from (ADR-0019 precedence). */
export const SETTING_SOURCES = ["default", "database", "environment"] as const;

export const settingSourceSchema = z.enum(SETTING_SOURCES);

export type SettingSource = z.infer<typeof settingSourceSchema>;

/**
 * The whitelisted setting keys (`backend/app/config/settings_registry.py`).
 * Kept here for the frontend's own bookkeeping (e.g. grouping keys into
 * Settings tabs) — the whitelist itself is enforced backend-side.
 */
export const SETTING_KEYS = [
  "queue_max_retries",
  "queue_ai_concurrency",
  "queue_render_concurrency",
  "whisper_model",
  "whisper_device",
  "ollama_host",
  "ollama_translation_model",
  "ollama_refinement_model",
  "mms_tts_model",
  "mms_tts_device",
  "preserve_intermediate_media",
  "ui_theme",
] as const;

export type SettingKey = (typeof SETTING_KEYS)[number];

/** One whitelisted setting as reported by `GET /api/v1/settings` (ADR-0019). */
export const settingSchema = z
  .object({
    key: z.string(),
    value: z.union([z.boolean(), z.number(), z.string()]),
    source: settingSourceSchema,
    type: z.string(),
    requires_restart: z.boolean(),
  })
  .transform((raw) => ({
    key: raw.key,
    value: raw.value,
    source: raw.source,
    type: raw.type,
    requiresRestart: raw.requires_restart,
  }));

export type Setting = z.output<typeof settingSchema>;

/** Settings list payload of `GET /api/v1/settings`. */
export const settingListSchema = z.array(settingSchema);

/** The three ADR-0019 theme choices; `system` resolves the OS preference. */
export const UI_THEMES = ["light", "dark", "system"] as const;

export const uiThemeSchema = z.enum(UI_THEMES);

export type UiTheme = z.infer<typeof uiThemeSchema>;

/** The one frontend-only whitelisted key (ADR-0019: `requires_restart: false`). */
export const UI_THEME_KEY: SettingKey = "ui_theme";

/** Default theme when no setting has loaded yet (ADR-0019 pydantic default). */
export const DEFAULT_UI_THEME: UiTheme = "system";

/** Find one setting by key in an effective-settings list, or undefined. */
export function findSetting(
  settings: readonly Setting[] | undefined,
  key: SettingKey,
): Setting | undefined {
  return settings?.find((setting) => setting.key === key);
}
