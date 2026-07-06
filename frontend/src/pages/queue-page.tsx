import type { ReactNode } from "react";
import { useState } from "react";

import { JobRow } from "@/components/queue/job-row";
import { QueueStatusPanel } from "@/components/queue/queue-status-panel";
import { Button } from "@/components/ui/button";
import {
  useCancelJob,
  useJobs,
  usePauseJob,
  useQueueEvents,
  useQueueStatus,
  useResumeJob,
  useRetryJob,
  useStartJob,
} from "@/hooks/use-queue";
import { ApiError } from "@/services/api-error";
import {
  JOB_STATUSES,
  statusLabel,
  type Job,
  type JobAction,
  type JobStatus,
} from "@/types/queue";
import { cn } from "@/utils/cn";

/**
 * Queue page (handbook parts 13/21, Queue View / Queue). Shows queue
 * occupancy, the job list with live status/stage/progress, and per-job
 * start/pause/resume/cancel/retry actions. Live updates arrive over the
 * ADR-0008 IPC events through `useQueueEvents` — this page never polls
 * (part 20, Streaming).
 *
 * Phase 6 has no real pipeline stages or importable videos yet (Video
 * Import is Phase 7); job creation exists for tests/dev only, so this
 * page legitimately renders an empty queue until Phase 7 feeds it.
 */
export function QueuePage() {
  useQueueEvents();

  const [statusFilter, setStatusFilter] = useState<JobStatus | undefined>(
    undefined,
  );
  const [pending, setPending] = useState<{
    jobId: string;
    action: JobAction;
  } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const jobsQuery = useJobs(statusFilter);
  const queueStatusQuery = useQueueStatus();

  const startJob = useStartJob();
  const pauseJob = usePauseJob();
  const resumeJob = useResumeJob();
  const cancelJob = useCancelJob();
  const retryJob = useRetryJob();

  const mutationsByAction = {
    start: startJob,
    pause: pauseJob,
    resume: resumeJob,
    cancel: cancelJob,
    retry: retryJob,
  } as const;

  const handleAction = (job: Job, action: JobAction): void => {
    setActionError(null);
    setPending({ jobId: job.id, action });
    mutationsByAction[action].mutate(job.id, {
      onError: (error: unknown) => {
        setActionError(
          error instanceof ApiError
            ? error.message
            : "The action could not be completed.",
        );
      },
      onSettled: () => {
        setPending(null);
      },
    });
  };

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Queue</h1>
        <p className="text-sm text-muted-foreground">
          Processing queue with job status, progress, and controls.
        </p>
      </header>

      {queueStatusQuery.isSuccess && (
        <QueueStatusPanel status={queueStatusQuery.data} />
      )}

      <div
        className="flex flex-wrap items-center gap-2"
        role="group"
        aria-label="Filter by status"
      >
        <FilterButton
          isActive={statusFilter === undefined}
          onClick={() => setStatusFilter(undefined)}
        >
          All
        </FilterButton>
        {JOB_STATUSES.map((status) => (
          <FilterButton
            key={status}
            isActive={statusFilter === status}
            onClick={() => setStatusFilter(status)}
          >
            {statusLabel(status)}
          </FilterButton>
        ))}
      </div>

      {actionError !== null && (
        <p className="text-sm text-destructive" role="alert">
          {actionError}
        </p>
      )}

      {jobsQuery.isPending && (
        <div className="flex flex-col gap-2" role="status">
          <p className="text-sm text-muted-foreground">Loading queue…</p>
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
        </div>
      )}

      {jobsQuery.isError && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-destructive/50 p-4">
          <p className="text-sm text-destructive" role="alert">
            The queue could not be loaded. {jobsQuery.error.message}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void jobsQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      )}

      {jobsQuery.isSuccess && jobsQuery.data.length === 0 && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">
            {statusFilter === undefined
              ? "No jobs yet"
              : `No ${statusLabel(statusFilter).toLowerCase()} jobs`}
          </p>
          <p className="text-sm text-muted-foreground">
            Jobs appear here once videos are imported and queued for
            processing.
          </p>
        </div>
      )}

      {jobsQuery.isSuccess && jobsQuery.data.length > 0 && (
        <ul aria-label="Jobs" className="flex flex-col gap-2">
          {jobsQuery.data.map((job) => (
            <JobRow
              key={job.id}
              job={job}
              pendingAction={pending?.jobId === job.id ? pending.action : null}
              onAction={handleAction}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

interface FilterButtonProps {
  readonly isActive: boolean;
  readonly onClick: () => void;
  readonly children: ReactNode;
}

function FilterButton({ isActive, onClick, children }: FilterButtonProps) {
  return (
    <button
      type="button"
      aria-pressed={isActive}
      onClick={onClick}
      className={cn(
        "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
        isActive
          ? "border-primary/50 bg-primary/10 text-primary"
          : "text-muted-foreground hover:bg-accent/50",
      )}
    >
      {children}
    </button>
  );
}
