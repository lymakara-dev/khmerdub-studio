import {
  Clapperboard,
  Film,
  FolderOpen,
  LayoutDashboard,
  ListVideo,
  ScrollText,
  Settings,
  Upload,
} from "lucide-react";

import type { NavigationItem } from "@/types/navigation";

/**
 * Sidebar navigation entries as prescribed by the Engineering Handbook
 * part 06 (Frontend Architecture, "Navigation").
 */
export const NAVIGATION_ITEMS: readonly NavigationItem[] = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard },
  { label: "Queue", path: "/queue", icon: ListVideo },
  { label: "Projects", path: "/projects", icon: FolderOpen },
  { label: "Videos", path: "/videos", icon: Film },
  { label: "Timeline", path: "/timeline", icon: Clapperboard },
  { label: "Export", path: "/export", icon: Upload },
  { label: "Settings", path: "/settings", icon: Settings },
  { label: "Logs", path: "/logs", icon: ScrollText },
];

/** All navigable page paths; used to validate persisted navigation state. */
export const PAGE_PATHS: readonly string[] = NAVIGATION_ITEMS.map(
  (item) => item.path,
);
