import type { LucideIcon } from "lucide-react";

/** A single entry in the application sidebar navigation. */
export interface NavigationItem {
  readonly label: string;
  readonly path: string;
  readonly icon: LucideIcon;
}
