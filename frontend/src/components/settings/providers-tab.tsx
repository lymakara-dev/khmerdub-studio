import { useEffect, useState } from "react";

import { RestartNote } from "@/components/settings/restart-note";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  useProviderHealth,
  useProviders,
  useTestProvider,
} from "@/hooks/use-providers";
import { useSettings, useUpdateSettings } from "@/hooks/use-settings";
import type { ProviderHealth } from "@/types/provider";
import { findSetting, type SettingKey } from "@/types/settings";

/**
 * The seven ADR-0019 provider model/device fields, grouped by provider in
 * display order.
 */
const PROVIDER_FIELDS: ReadonlyArray<{ key: SettingKey; label: string }> = [
  { key: "whisper_model", label: "Whisper model" },
  { key: "whisper_device", label: "Whisper device" },
  { key: "ollama_host", label: "Ollama host" },
  { key: "ollama_translation_model", label: "Ollama translation model" },
  { key: "ollama_refinement_model", label: "Ollama refinement model" },
  { key: "mms_tts_model", label: "MMS-TTS model" },
  { key: "mms_tts_device", label: "MMS-TTS device" },
];

/**
 * Providers tab (part 21, Settings): the four registered providers with
 * on-demand health/test actions, plus the provider model/device setting
 * fields. There is no `provider.health` push event (see
 * `provider-service.ts`) — health is fetched once on mount and refreshed
 * only through the explicit "Refresh health"/"Test" actions below, never
 * a subscription.
 */
export function ProvidersTab() {
  const providersQuery = useProviders();
  const healthQuery = useProviderHealth();
  const testProvider = useTestProvider();
  const settingsQuery = useSettings();
  const updateSettings = useUpdateSettings();
  const [values, setValues] = useState<Readonly<Record<string, string>>>({});
  const [testingId, setTestingId] = useState<string | null>(null);

  useEffect(() => {
    if (settingsQuery.data === undefined) {
      return;
    }
    const next: Record<string, string> = {};
    for (const field of PROVIDER_FIELDS) {
      const setting = findSetting(settingsQuery.data, field.key);
      next[field.key] = setting === undefined ? "" : String(setting.value);
    }
    setValues(next);
  }, [settingsQuery.data]);

  const handleTest = (providerId: string): void => {
    setTestingId(providerId);
    testProvider.mutate(providerId, { onSettled: () => setTestingId(null) });
  };

  const handleSave = (): void => {
    updateSettings.mutate({ ...values });
  };

  const healthById = new Map<string, ProviderHealth>(
    (healthQuery.data ?? []).map((health) => [health.id, health]),
  );

  const requiresRestart =
    findSetting(settingsQuery.data, "whisper_model")?.requiresRestart ?? true;

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium">Registered providers</h2>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={healthQuery.isFetching}
            onClick={() => void healthQuery.refetch()}
          >
            {healthQuery.isFetching ? "Refreshing…" : "Refresh health"}
          </Button>
        </div>

        {providersQuery.isPending && (
          <p className="text-sm text-muted-foreground" role="status">
            Loading providers…
          </p>
        )}

        {providersQuery.isError && (
          <p className="text-sm text-destructive" role="alert">
            Providers could not be loaded. {providersQuery.error.message}
          </p>
        )}

        {providersQuery.isSuccess && (
          <ul aria-label="Registered providers" className="flex flex-col gap-2">
            {providersQuery.data.map((provider) => {
              const health = healthById.get(provider.id);
              return (
                <li
                  key={provider.id}
                  className="flex items-center justify-between gap-4 rounded-md border p-3 text-sm"
                >
                  <div>
                    <p className="font-medium">{provider.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {provider.category} · {provider.id}
                    </p>
                    {health !== undefined && (
                      <p className="text-xs text-muted-foreground">
                        Status: {health.status} · model: {health.model} ·{" "}
                        {health.modelLoaded ? "loaded" : "not loaded"}
                      </p>
                    )}
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={testingId === provider.id}
                    onClick={() => {
                      handleTest(provider.id);
                    }}
                  >
                    {testingId === provider.id ? "Testing…" : "Test"}
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
        {testProvider.isError && (
          <p className="text-sm text-destructive" role="alert">
            {testProvider.error.message}
          </p>
        )}
      </section>

      <fieldset className="flex flex-col gap-3">
        <legend className="mb-2 text-sm font-medium">
          Model &amp; device settings
        </legend>
        {PROVIDER_FIELDS.map((field) => (
          <div key={field.key} className="flex flex-col gap-2">
            <Label htmlFor={`setting-${field.key}`}>{field.label}</Label>
            <Input
              id={`setting-${field.key}`}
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
      </fieldset>
    </div>
  );
}
