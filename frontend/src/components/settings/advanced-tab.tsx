import { useState } from "react";

import { RestartNote } from "@/components/settings/restart-note";
import { Button } from "@/components/ui/button";
import { useSettings, useUpdateSettings } from "@/hooks/use-settings";

/**
 * Advanced tab (part 21, Settings): the raw whitelisted key/value list
 * from `GET /settings` (key, effective value, source, type) with a
 * reset-to-default control per key — `PATCH {key: null}` (ADR-0019).
 */
export function AdvancedTab() {
  const settingsQuery = useSettings();
  const updateSettings = useUpdateSettings();
  const [resettingKey, setResettingKey] = useState<string | null>(null);

  if (settingsQuery.isPending) {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Loading settings…
      </p>
    );
  }

  if (settingsQuery.isError) {
    return (
      <p className="text-sm text-destructive" role="alert">
        Settings could not be loaded. {settingsQuery.error.message}
      </p>
    );
  }

  const handleReset = (key: string): void => {
    setResettingKey(key);
    updateSettings.mutate(
      { [key]: null },
      { onSettled: () => setResettingKey(null) },
    );
  };

  return (
    <div className="flex flex-col gap-4">
      <ul aria-label="All settings" className="flex flex-col gap-2">
        {settingsQuery.data.map((setting) => {
          const isResetting = updateSettings.isPending && resettingKey === setting.key;
          return (
            <li
              key={setting.key}
              className="flex items-center justify-between gap-4 rounded-md border p-3 text-sm"
            >
              <div className="flex flex-col gap-1">
                <p className="font-mono">{setting.key}</p>
                <p className="text-xs text-muted-foreground">
                  value: {String(setting.value)} · source: {setting.source} · type:{" "}
                  {setting.type}
                </p>
                <RestartNote requiresRestart={setting.requiresRestart} />
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={setting.source === "default" || isResetting}
                onClick={() => {
                  handleReset(setting.key);
                }}
              >
                {isResetting ? "Resetting…" : "Reset to default"}
              </Button>
            </li>
          );
        })}
      </ul>
      {updateSettings.isError && (
        <p className="text-sm text-destructive" role="alert">
          {updateSettings.error.message}
        </p>
      )}
    </div>
  );
}
