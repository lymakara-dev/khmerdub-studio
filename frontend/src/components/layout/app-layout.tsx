import { Outlet } from "react-router-dom";

import { Sidebar } from "@/components/layout/sidebar";
import { StatusBar } from "@/components/layout/status-bar";
import { TopBar } from "@/components/layout/top-bar";
import { useLastOpenedPage } from "@/hooks/use-last-opened-page";
import type { NavigationItem } from "@/types/navigation";

interface AppLayoutProps {
  readonly navigationItems: readonly NavigationItem[];
  readonly statusMessage: string;
}

/**
 * Base application shell per Engineering Handbook part 06:
 * top bar, sidebar, main workspace, and status bar.
 */
export function AppLayout({ navigationItems, statusMessage }: AppLayoutProps) {
  useLastOpenedPage();

  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <TopBar />
      <div className="flex min-h-0 flex-1">
        <Sidebar items={navigationItems} />
        <main className="min-w-0 flex-1 overflow-auto p-6">
          <Outlet />
        </main>
      </div>
      <StatusBar message={statusMessage} />
    </div>
  );
}
