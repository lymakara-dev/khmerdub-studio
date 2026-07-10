import { Ban, Pause, Play, RotateCcw } from "lucide-react";

import { RenderOutputSummary } from "@/components/queue/render-output";
import { Button } from "@/components/ui/button";
import {
  availableJobActions,
  priorityLabel,
  stageLabel,
  statusLabel,
  type Job,
  type JobAction,
} from "@/types/queue";
import { cn } from "@/utils/cn";

/**
 * One row of the queue job list (handbook parts 13/21, Queue View /
 * Queue). Purely presentational (part 21: no business logic inside
 * presentation components) — the page owns the action mutations and
 * passes down which action, if any, is in flight for this job. The one
 * internal read is the completed-job render output (Phase 16 WP-3;
 * ADR-0016), fetched per row by `RenderOutputSummary` — the same accepted
 * per-row read posture as `components/videos/video-list-item.tsx`.
 */

interface JobRowProps {
  readonly job: Job;
  /** The action currently in flight for this job, or null. */
  readonly pendingAction: JobAction | null;
  readonly onAction: (job: Job, action: JobAction) => void;
}

const STATUS_STYLES: Readonly<Record<string, string>> = {
  created: "bg-muted text-muted-foreground",
  validating: "bg-info/10 text-info",
  waiting: "bg-info/10 text-info",
  running: "bg-primary/10 text-primary",
  paused: "bg-warning/10 text-warning",
  completed: "bg-success/10 text-success",
  failed: "bg-destructive/10 text-destructive",
  cancelled: "bg-muted text-muted-foreground",
};

const ACTION_CONFIG: Readonly<
  Record<JobAction, { label: string; icon: typeof Play; destructive?: boolean }>
> = {
  start: { label: "Start", icon: Play },
  pause: { label: "Pause", icon: Pause },
  resume: { label: "Resume", icon: Play },
  cancel: { label: "Cancel", icon: Ban, destructive: true },
  retry: { label: "Retry", icon: RotateCcw },
};

export function JobRow({ job, pendingAction, onAction }: JobRowProps) {
  const actions = availableJobActions(job.status);

  return (
    <li className="flex items-center gap-4 rounded-lg border bg-background p-4">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={cn(
              "shrink-0 rounded-full px-2 py-0.5 text-xs font-medium",
              STATUS_STYLES[job.status] ?? "bg-muted text-muted-foreground",
            )}
          >
            {statusLabel(job.status)}
          </span>
          <span className="truncate text-sm font-medium">
            Video {job.videoId}
          </span>
          <span className="shrink-0 text-xs text-muted-foreground">
            {priorityLabel(job.priority)} priority
          </span>
          {job.retryCount > 0 && (
            <span className="shrink-0 text-xs text-muted-foreground">
              {job.retryCount} {job.retryCount === 1 ? "retry" : "retries"}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <span className="w-32 shrink-0 truncate text-xs text-muted-foreground">
            {stageLabel(job.stage)}
          </span>
          <div
            role="progressbar"
            aria-label={`${stageLabel(job.stage)} progress`}
            aria-valuenow={Math.round(job.progress)}
            aria-valuemin={0}
            aria-valuemax={100}
            className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-accent"
          >
            <div
              className="h-full rounded-full bg-primary transition-[width]"
              style={{ width: `${Math.min(100, Math.max(0, job.progress))}%` }}
            />
          </div>
          <span className="w-10 shrink-0 text-right text-xs text-muted-foreground">
            {Math.round(job.progress)}%
          </span>
        </div>
        {job.errorMessage !== null && (
          <p className="text-xs text-destructive" role="alert">
            {job.errorCode ? `${job.errorCode}: ` : ""}
            {job.errorMessage}
          </p>
        )}
        {job.status === "completed" && <RenderOutputSummary jobId={job.id} />}
      </div>
      <div className="flex shrink-0 items-center gap-1">
        {actions.map((action) => {
          const config = ACTION_CONFIG[action];
          const Icon = config.icon;
          return (
            <Button
              key={action}
              size="sm"
              variant="outline"
              className={
                config.destructive ? "text-destructive hover:text-destructive" : undefined
              }
              disabled={pendingAction !== null}
              onClick={() => onAction(job, action)}
            >
              <Icon aria-hidden="true" />
              {pendingAction === action ? `${config.label}…` : config.label}
            </Button>
          );
        })}
        {actions.length === 0 && (
          <span className="text-xs text-muted-foreground">No actions</span>
        )}
      </div>
    </li>
  );
}
