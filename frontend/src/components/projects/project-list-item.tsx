import { Clapperboard, FolderOpen, Pencil, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useProjectThumbnail } from "@/hooks/use-projects";
import type { Project } from "@/types/project";
import { cn } from "@/utils/cn";

/**
 * One row of the recent-first project library list. Purely
 * presentational (part 21: no business logic inside presentation
 * components) except for the internal thumbnail read below — the page
 * owns the open/rename/delete workflows, but each row fetches its own
 * thumbnail independently (Phase 17 WP-3; ADR-0017), the same per-item
 * posture as `video-list-item.tsx`'s asset fetch. The thumbnail image
 * renders from the ADR-0010 base64 payload when present; the muted
 * icon placeholder covers loading, null-content (a valid success state
 * — most projects start without a thumbnail), and error states.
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
  const thumbnailQuery = useProjectThumbnail(project.id);
  const thumbnail = thumbnailQuery.data;
  return (
    <li
      aria-current={isActive ? "true" : undefined}
      className={cn(
        "flex items-center gap-4 rounded-lg border bg-background p-4",
        isActive && "border-primary/50 bg-accent/40",
      )}
    >
      {thumbnail !== undefined &&
      thumbnail.contentBase64 !== null &&
      thumbnail.mimeType !== null ? (
        <img
          src={`data:${thumbnail.mimeType};base64,${thumbnail.contentBase64}`}
          alt=""
          className="size-16 shrink-0 rounded-md border object-cover"
        />
      ) : (
        <div
          aria-hidden="true"
          className="flex size-16 shrink-0 items-center justify-center rounded-md border bg-accent/30"
        >
          <Clapperboard className="size-6 text-muted-foreground" />
        </div>
      )}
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
