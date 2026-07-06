import { FolderOpen, Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Project } from "@/types/project";
import { cn } from "@/utils/cn";

/**
 * One row of the recent-first project library list. Purely
 * presentational (part 21: no business logic inside presentation
 * components); the page owns the open/rename/delete workflows.
 */

interface ProjectListItemProps {
  readonly project: Project;
  /** Whether this project is the renderer's active project. */
  readonly isActive: boolean;
  /** Disables the Open action while an open command is in flight. */
  readonly isOpening: boolean;
  readonly onOpen: (project: Project) => void;
  readonly onRename: (project: Project) => void;
  readonly onDelete: (project: Project) => void;
}

export function ProjectListItem({
  project,
  isActive,
  isOpening,
  onOpen,
  onRename,
  onDelete,
}: ProjectListItemProps) {
  return (
    <li
      aria-current={isActive ? "true" : undefined}
      className={cn(
        "flex items-center gap-4 rounded-lg border bg-background p-4",
        isActive && "border-primary/50 bg-accent/40",
      )}
    >
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium">{project.name}</span>
          {isActive && (
            <span className="shrink-0 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
              Open
            </span>
          )}
        </div>
        <span className="truncate text-xs text-muted-foreground">
          {project.rootPath}
        </span>
        {project.description !== null && project.description !== "" && (
          <span className="truncate text-xs text-muted-foreground">
            {project.description}
          </span>
        )}
        <span className="text-xs text-muted-foreground">
          {formatLastOpened(project.lastOpenedAt)}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        <Button
          size="sm"
          variant="outline"
          disabled={isOpening}
          onClick={() => onOpen(project)}
        >
          <FolderOpen aria-hidden="true" />
          Open
        </Button>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label={`Rename ${project.name}`}
          onClick={() => onRename(project)}
        >
          <Pencil aria-hidden="true" />
        </Button>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label={`Delete ${project.name}`}
          className="text-destructive hover:text-destructive"
          onClick={() => onDelete(project)}
        >
          <Trash2 aria-hidden="true" />
        </Button>
      </div>
    </li>
  );
}

/** Human-readable recency caption for a project row. */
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
