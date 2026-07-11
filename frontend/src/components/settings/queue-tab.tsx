import { useEffect, useState } from "react";

import { RestartNote } from "@/components/settings/restart-note";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useSettings, useUpdateSettings } from "@/hooks/use-settings";
import { findSetting, type SettingKey } from "@/types/settings";

/** The three ADR-0019 queue tuning fields, in display order. */
const FIELDS: ReadonlyArray<{ key: SettingKey; label: string }> = [
  { key: "queue_max_retries", label: "Maximum automatic retries" },
  { key: "queue_ai_concurrency", label: "AI stage concurrency" },
  { key: "queue_render_concurrency", label: "Render stage concurrency" },
];

/**
 * Queue tab (part 21, Settings): the queue tuning fields
 * (`queue_max_retries`/`queue_ai_concurrency`/`queue_render_concurrency`).
 * All three are backend-consumed at queue-engine construction time
 * (ADR-0019), so every change carries a restart note.
 */
export function QueueTab() {
  const settingsQuery = useSettings();
  const updateSettings = useUpdateSettings();
  const [values, setValues] = useState<Readonly<Record<string, string>>>({});

  // Resync local editable state whenever the effective settings load or
  // change (e.g. after a successful save refreshes the cache), mirroring
  // `rename-project-dialog.tsx`'s prefill-on-source-change pattern.
  useEffect(() => {
    if (settingsQuery.data === undefined) {
      return;
    }
    const next: Record<string, string> = {};
    for (const field of FIELDS) {
      const setting = findSetting(settingsQuery.data, field.key);
      next[field.key] = setting === undefined ? "" : String(setting.value);
    }
    setValues(next);
  }, [settingsQuery.data]);

  if (settingsQuery.isPending) {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Loading queue settings…
      </p>
    );
  }

  if (settingsQuery.isError) {
    return (
      <p className="text-sm text-destructive" role="alert">
        Queue settings could not be loaded. {settingsQuery.error.message}
      </p>
    );
  }

  const requiresRestart =
    findSetting(settingsQuery.data, "queue_max_retries")?.requiresRestart ?? true;

  const handleSave = (): void => {
    const patch: Record<string, number> = {};
    for (const field of FIELDS) {
      const parsed = Number(values[field.key]);
      if (Number.isFinite(parsed)) {
        patch[field.key] = Math.trunc(parsed);
      }
    }
    updateSettings.mutate(patch);
  };

  return (
    <div className="flex flex-col gap-4">
      {FIELDS.map((field) => (
        <div key={field.key} className="flex flex-col gap-2">
          <Label htmlFor={`setting-${field.key}`}>{field.label}</Label>
          <Input
            id={`setting-${field.key}`}
            type="number"
            value={values[field.key] ?? ""}
            onChange={(event) => {
              const { value } = event.target;
              setValues((current) => ({ ...current, [field.key]: value }));
            }}
          />
        </div>
      ))}
      <RestartNote requiresRestart={requiresRestart} />
      {updateSettings.isError && (
        <p className="text-sm text-destructive" role="alert">
          {updateSettings.error.message}
        </p>
      )}
      <div>
        <Button type="button" disabled={updateSettings.isPending} onClick={handleSave}>
          {updateSettings.isPending ? "Saving…" : "Save changes"}
        </Button>
      </div>
    </div>
  );
}
