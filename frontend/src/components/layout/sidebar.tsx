import { NavLink } from "react-router-dom";

import type { NavigationItem } from "@/types/navigation";
import { cn } from "@/utils/cn";

interface SidebarProps {
  readonly items: readonly NavigationItem[];
}

/** Sidebar navigation of the application shell. Highlights the active page. */
export function Sidebar({ items }: SidebarProps) {
  return (
    <aside className="flex w-56 shrink-0 flex-col border-r bg-sidebar text-sidebar-foreground">
      <nav aria-label="Primary" className="flex flex-col gap-1 p-2">
        {items.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === "/"}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                "focus-visible:ring-2 focus-visible:ring-sidebar-ring focus-visible:outline-none",
                isActive
                  ? "bg-sidebar-accent text-sidebar-accent-foreground"
                  : "text-muted-foreground hover:bg-sidebar-accent/50 hover:text-sidebar-foreground",
              )
            }
          >
            <item.icon aria-hidden="true" className="size-4" />
            {item.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
