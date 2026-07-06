import { JOB_STATUSES, statusLabel, type QueueStatus } from "@/types/queue";

/**
 * Queue occupancy summary (handbook parts 13/21, Queue View: counts and
 * running-slot occupancy). Purely presentational; the page supplies the
 * `GET /api/v1/queue/status` snapshot.
 */
interface QueueStatusPanelProps {
  readonly status: QueueStatus;
}

export function QueueStatusPanel({ status }: QueueStatusPanelProps) {
  const runningPipelines = Object.entries(status.runningJobIds).filter(
    ([, ids]) => ids.length > 0,
  );

  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-background p-4">
      <div className="flex flex-wrap gap-4">
        {JOB_STATUSES.map((status_) => (
          <div key={status_} className="flex flex-col">
            <span className="text-xs text-muted-foreground">
              {statusLabel(status_)}
            </span>
            <span className="text-lg font-semibold tabular-nums">
              {status.countsByStatus[status_] ?? 0}
            </span>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-4 border-t pt-3 text-xs text-muted-foreground">
        <span>{status.waitingCount} waiting to run</span>
        {runningPipelines.length === 0 ? (
          <span>No pipeline occupied</span>
        ) : (
          runningPipelines.map(([kind, ids]) => (
            <span key={kind}>
              {kind} pipeline: {ids.length} running
            </span>
          ))
        )}
      </div>
    </div>
  );
}
