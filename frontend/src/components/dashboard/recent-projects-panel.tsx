import { Clapperboard } from "lucide-react";
import { Link } from "react-router-dom";

import type { Project } from "@/types/project";

/** Rows shown before the panel defers to the full Projects page. */
const MAX_RECENT_PROJECTS = 5;

interface RecentProjectsPanelProps {
  readonly projects: readonly Project[];
}

/**
 * Dashboard "Recent projects" panel (part 21; ADR-0020 WP-3). The backend
 * already orders `GET /api/v1/projects` most-recently-opened first
 * (ADR-0007), so this panel is simply the first few rows of the same
 * `useProjects()` list the Projects page renders — no new query, no
 * duplicated recency logic. Read-only: opening/renaming/deleting a
 * project stays on the full Projects page (`ProjectListItem`); this
 * panel only links there, matching `TimelinePage`'s "browse here, act
 * there" posture.
 */
export function RecentProjectsPanel({ projects }: RecentProjectsPanelProps) {
  const recent = projects.slice(0, MAX_RECENT_PROJECTS);

  if (recent.length === 0) {
    return (
      <div className="flex flex-col items-start gap-2 rounded-lg border border-dashed p-4">
        <p className="text-sm font-medium">No projects yet</p>
        <Link to="/projects" className="text-sm text-primary hover:underline">
          Create your first project
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-background p-4">
      <ul aria-label="Recent projects" className="flex flex-col gap-2">
        {recent.map((project) => (
          <li key={project.id} className="flex items-center gap-3">
            <Clapperboard
              aria-hidden="true"
              className="size-4 shrink-0 text-muted-foreground"
            />
            <div className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-sm font-medium">
                {project.name}
              </span>
              <span className="truncate text-xs text-muted-foreground">
                {formatLastOpened(project.lastOpenedAt)}
              </span>
            </div>
          </li>
        ))}
      </ul>
      <Link
        to="/projects"
        className="self-start text-xs font-medium text-primary hover:underline"
      >
        View all projects
      </Link>
    </div>
  );
}

/** Human-readable recency caption, mirroring `ProjectListItem`'s. */
function formatLastOpened(lastOpenedAt: string | null): string {
  if (lastOpenedAt === null) {
    return "Never opened";
  }
  const timestamp = new Date(lastOpenedAt);
  if (Number.isNaN(timestamp.getTime())) {
    return "Never opened";
  }
  return `Last opened ${timestamp.toLocaleString()}`;
}
