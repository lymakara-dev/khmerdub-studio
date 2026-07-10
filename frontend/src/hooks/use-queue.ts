import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { useEffect } from "react";

import { getIpcApi } from "@/services/ipc-client";
import {
  cancelJob,
  getJobRecord,
  getJobRenderJobs,
  getQueueStatus,
  listJobRecords,
  pauseJob,
  resumeJob,
  retryJob,
  startJob,
} from "@/services/queue-service";
import {
  progressPayloadSchema,
  queueEventSchema,
  type Job,
  type JobStatus,
} from "@/types/queue";

/**
 * Queue server state (handbook part 06, "State Management": server state
 * in TanStack Query; part 20, "Streaming": never poll). The job list and
 * queue status queries are the source of truth; `useQueueEvents` is the
 * one place that reacts to the eight read-only IPC events (ADR-0008) and
 * keeps that cache fresh without ever polling.
 */

/** Base key for every job list variant, keyed by its optional status filter. */
export const JOBS_QUERY_KEY_PREFIX = ["jobs"] as const;

/** Query key for one job-list variant (all jobs, or one status filter). */
export function jobsQueryKey(statusFilter?: JobStatus) {
  return [...JOBS_QUERY_KEY_PREFIX, statusFilter ?? "all"] as const;
}

export const QUEUE_STATUS_QUERY_KEY = ["queue", "status"] as const;

/** Query the job list, optionally filtered by an ADR-0008 status. */
export function useJobs(statusFilter?: JobStatus) {
  return useQuery({
    queryKey: jobsQueryKey(statusFilter),
    queryFn: ({ signal }) => listJobRecords(statusFilter, signal),
  });
}

/** Query key for a single job by id. */
export function jobQueryKey(jobId: string) {
  return [...JOBS_QUERY_KEY_PREFIX, jobId] as const;
}

/**
 * Query a single job by id (e.g. a video's linked job, ADR-0010's
 * `job_id`). Disabled when `jobId` is null — a video may have no linked
 * job (a logged `create_job` failure at import, or a pre-Phase-8 video).
 * The query key shares the `JOBS_QUERY_KEY_PREFIX` root with the job-list
 * queries above, so it is refreshed by the same broad
 * `invalidateQueueQueries` every queue action already triggers, instead
 * of living in its own disconnected cache bucket.
 */
export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: jobQueryKey(jobId ?? "none"),
    queryFn: ({ signal }) => getJobRecord(jobId as string, signal),
    enabled: jobId !== null,
  });
}

/** Query key for a job's render records. */
export function jobRenderJobsQueryKey(jobId: string) {
  return [...JOBS_QUERY_KEY_PREFIX, jobId, "render-jobs"] as const;
}

/**
 * Query a job's render records (Phase 16 WP-3; ADR-0016): encoder,
 * preset, output path, completed, duration — metadata only. Disabled when
 * `jobId` is null, mirroring `useJob` — callers pass null for jobs whose
 * status cannot have a render output yet. The key shares the
 * `JOBS_QUERY_KEY_PREFIX` root so the broad invalidation every queue
 * event already triggers refreshes it when a job completes.
 */
export function useJobRenderJobs(jobId: string | null) {
  return useQuery({
    queryKey: jobRenderJobsQueryKey(jobId ?? "none"),
    queryFn: ({ signal }) => getJobRenderJobs(jobId as string, signal),
    enabled: jobId !== null,
  });
}

/** Query queue occupancy (counts by status, running job ids, waiting count). */
export function useQueueStatus() {
  return useQuery({
    queryKey: QUEUE_STATUS_QUERY_KEY,
    queryFn: ({ signal }) => getQueueStatus(signal),
  });
}

/** Invalidate every job-list variant and the queue status snapshot. */
async function invalidateQueueQueries(queryClient: QueryClient): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: JOBS_QUERY_KEY_PREFIX }),
    queryClient.invalidateQueries({ queryKey: QUEUE_STATUS_QUERY_KEY }),
  ]);
}

/** Submit a `created` job for validation and queueing. */
export function useStartJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => startJob(jobId),
    onSuccess: () => invalidateQueueQueries(queryClient),
  });
}

/** Ask a running job to pause once its current stage finishes. */
export function usePauseJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => pauseJob(jobId),
    onSuccess: () => invalidateQueueQueries(queryClient),
  });
}

/** Resume a paused job. */
export function useResumeJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => resumeJob(jobId),
    onSuccess: () => invalidateQueueQueries(queryClient),
  });
}

/** Cancel a job. */
export function useCancelJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => cancelJob(jobId),
    onSuccess: () => invalidateQueueQueries(queryClient),
  });
}

/** Manually requeue a failed job. */
export function useRetryJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => retryJob(jobId),
    onSuccess: () => invalidateQueueQueries(queryClient),
  });
}

/**
 * Patch every cached job-list array in place: replace the entry matching
 * `jobId` with the merged patch, leaving every other cached list (and any
 * cache with no matching entry) untouched. Used by `progress.updated`,
 * which fires far more often than the lifecycle events above and would
 * cause needless refetch churn if it only ever invalidated (part 06:
 * "server events invalidate/patch").
 */
function patchJobInJobLists(
  queryClient: QueryClient,
  jobId: string,
  patch: Partial<Job>,
): void {
  queryClient.setQueriesData<Job[]>(
    { queryKey: JOBS_QUERY_KEY_PREFIX },
    (jobs) => jobs?.map((job) => (job.id === jobId ? { ...job, ...patch } : job)),
  );
}

/**
 * Subscribe once to the eight ADR-0008 read-only queue IPC events and keep
 * the job list / queue status caches fresh without polling (part 06;
 * part 20, "Streaming": "Never poll for progress"):
 *
 * - `queue.updated`, `job.*`, `stage.*` invalidate the job list and queue
 *   status queries — the affected rows are refetched from the backend.
 * - `progress.updated` (far higher frequency: one event per pipeline tick)
 *   instead patches the cached job rows directly with the new stage,
 *   percentage, and status, avoiding a refetch storm.
 *
 * Outside Electron (no preload API — plain-browser dev or a test that has
 * not stubbed `window.khmerdub`) this is a no-op: there is no event source
 * to subscribe to, exactly like the other `on*` IPC subscriptions.
 */
export function useQueueEvents(): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    const api = getIpcApi();
    if (api === undefined) {
      return undefined;
    }

    const invalidate = (payload: unknown): void => {
      const parsed = queueEventSchema.safeParse(payload);
      if (!parsed.success) {
        return;
      }
      void invalidateQueueQueries(queryClient);
    };

    const patchProgress = (payload: unknown): void => {
      const parsed = progressPayloadSchema.safeParse(payload);
      if (!parsed.success) {
        return;
      }
      const { jobId, stage, percentage, status } = parsed.data;
      patchJobInJobLists(queryClient, jobId, { stage, progress: percentage, status });
    };

    const unsubscribers = [
      api.onQueueUpdated(invalidate),
      api.onJobCreated(invalidate),
      api.onJobStarted(invalidate),
      api.onJobCompleted(invalidate),
      api.onJobFailed(invalidate),
      api.onStageStarted(invalidate),
      api.onStageCompleted(invalidate),
      api.onProgressUpdated(patchProgress),
    ];

    return () => {
      for (const unsubscribe of unsubscribers) {
        unsubscribe();
      }
    };
  }, [queryClient]);
}
