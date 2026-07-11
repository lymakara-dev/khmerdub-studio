import { useEffect, useState } from "react";

import { RestartNote } from "@/components/settings/restart-note";
import { Button } from "@/components/ui/button";
import { useSettings, useUpdateSettings } from "@/hooks/use-settings";
import { findSetting } from "@/types/settings";

const KEY = "preserve_intermediate_media" as const;

/**
 * Rendering tab (part 21, Settings): `preserve_intermediate_media`
 * (ADR-0017). Per ADR-0019, the render preset itself (encoder, bitrate,
 * resolution) is deliberately NOT tunable yet — the worker pins
 * `standard` per ADR-0016 and wiring a preset setting through the render
 * path is deferred with the other re-encode options, so this tab
 * intentionally has only the one field.
 */
export function RenderingTab() {
  const settingsQuery = useSettings();
  const updateSettings = useUpdateSettings();
  const [preserve, setPreserve] = useState(false);

  useEffect(() => {
    const setting = findSetting(settingsQuery.data, KEY);
    if (setting !== undefined) {
      setPreserve(Boolean(setting.value));
    }
  }, [settingsQuery.data]);

  if (settingsQuery.isPending) {
    return (
      <p className="text-sm text-muted-foreground" role="status">
        Loading rendering settings…
      </p>
    );
  }

  if (settingsQuery.isError) {
    return (
      <p className="text-sm text-destructive" role="alert">
        Rendering settings could not be loaded. {settingsQuery.error.message}
      </p>
    );
  }

  const requiresRestart = findSetting(settingsQuery.data, KEY)?.requiresRestart ?? true;

  const handleSave = (): void => {
    updateSettings.mutate({ [KEY]: preserve });
  };

  return (
    <div className="flex flex-col gap-4">
      <label className="flex w-fit items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={preserve}
          onChange={(event) => {
            setPreserve(event.target.checked);
          }}
          aria-label="Preserve intermediate media files"
        />
        Preserve intermediate media files after a job completes
      </label>
      <p className="text-xs text-muted-foreground">
        The render preset (encoder, bitrate, resolution) is not yet
        configurable here — the pipeline uses a fixed standard preset.
      </p>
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
