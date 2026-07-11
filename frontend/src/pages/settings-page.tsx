import { useState } from "react";

import { AdvancedTab } from "@/components/settings/advanced-tab";
import { AppearanceTab } from "@/components/settings/appearance-tab";
import { GeneralTab } from "@/components/settings/general-tab";
import { ProvidersTab } from "@/components/settings/providers-tab";
import { QueueTab } from "@/components/settings/queue-tab";
import { RenderingTab } from "@/components/settings/rendering-tab";
import { cn } from "@/utils/cn";

/** The six part 21 Settings tabs, in display order. */
const TABS = [
  { id: "general", label: "General" },
  { id: "appearance", label: "Appearance" },
  { id: "providers", label: "Providers" },
  { id: "queue", label: "Queue" },
  { id: "rendering", label: "Rendering" },
  { id: "advanced", label: "Advanced" },
] as const;

type TabId = (typeof TABS)[number]["id"];

/**
 * Settings page (part 21, Settings; ADR-0019 "Frontend"): six tabs —
 * General/Appearance/Providers/Queue/Rendering/Advanced. No tabs
 * component exists in this codebase's UI kit (`components/ui` has only
 * button/dialog/input/label), so the tab bar is hand-rolled: plain
 * buttons plus conditional panel rendering, matching the repo's other
 * hand-rolled UI (e.g. `export-page.tsx`'s fieldset/radio patterns)
 * rather than installing a new dependency.
 */
export function SettingsPage() {
  const [activeTab, setActiveTab] = useState<TabId>("general");

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">
          Application preferences, providers, and appearance options.
        </p>
      </header>

      <div
        role="tablist"
        aria-label="Settings sections"
        className="flex gap-1 border-b"
      >
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={cn(
              "border-b-2 px-3 py-2 text-sm font-medium transition-colors",
              activeTab === tab.id
                ? "border-primary text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
            onClick={() => {
              setActiveTab(tab.id);
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div role="tabpanel">
        {activeTab === "general" && <GeneralTab />}
        {activeTab === "appearance" && <AppearanceTab />}
        {activeTab === "providers" && <ProvidersTab />}
        {activeTab === "queue" && <QueueTab />}
        {activeTab === "rendering" && <RenderingTab />}
        {activeTab === "advanced" && <AdvancedTab />}
      </div>
    </section>
  );
}
