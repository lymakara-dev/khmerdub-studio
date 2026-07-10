import { z } from "zod";

import { apiGet, apiPost } from "@/services/api-client";
import {
  jobListSchema,
  jobLogListSchema,
  jobSchema,
  jobStageListSchema,
  queueStatusSchema,
  renderJobListSchema,
  type Job,
  type JobLog,
  type JobStage,
  type JobStatus,
  type QueueStatus,
  type RenderJob,
} from "@/types/queue";

/**
 * Service functions for the queue/jobs data plane (`/api/v1/queue`,
 * `/api/v1/jobs`, handbook part 20). Mirrors `project-service.ts`: every
 * function goes through the transport-agnostic `apiGet`/`apiPost` helpers,
 * which route over IPC inside Electron (see the `ipc-client.ts` route
 * table) and fall back to direct HTTP in a plain browser or test.
 *
 * Unlike the project shell commands, none of the five queue actions carry
 * shell-only side effects (no active-project-style client state to
 * update), so they are proxied the same uniform way as the read-only
 * endpoints below rather than needing a separate "shell command" service.
 */

/** `POST /queue/pause|cancel` return `data: null` per part 20. */
const nullDataSchema = z.null();

/** List jobs, optionally filtered by an ADR-0008 status. */
export function listJobRecords(
  statusFilter?: JobStatus,
  signal?: AbortSignal,
): Promise<Job[]> {
  const path = statusFilter === undefined ? "/jobs" : `/jobs?status=${statusFilter}`;
  return apiGet(path, jobListSchema, { signal });
}

/** Fetch a single job record. */
export function getJobRecord(jobId: string, signal?: AbortSignal): Promise<Job> {
  return apiGet(`/jobs/${jobId}`, jobSchema, { signal });
}

/** Fetch a job's synthesized log history. */
export function getJobLogs(jobId: string, signal?: AbortSignal): Promise<JobLog[]> {
  return apiGet(`/jobs/${jobId}/logs`, jobLogListSchema, { signal });
}

/** Fetch a job's stage checkpoints. */
export function getJobStages(
  jobId: string,
  signal?: AbortSignal,
): Promise<JobStage[]> {
  return apiGet(`/jobs/${jobId}/stages`, jobStageListSchema, { signal });
}

/**
 * Fetch a job's render records (ADR-0016): encoder, preset, output path,
 * completed, duration — metadata only, never the rendered MP4's bytes.
 */
export function getJobRenderJobs(
  jobId: string,
  signal?: AbortSignal,
): Promise<RenderJob[]> {
  return apiGet(`/jobs/${jobId}/render-jobs`, renderJobListSchema, { signal });
}

/** Fetch queue occupancy (counts by status, running job ids, waiting count). */
export function getQueueStatus(signal?: AbortSignal): Promise<QueueStatus> {
  return apiGet("/queue/status", queueStatusSchema, { signal });
}

/** Submit a `created` job for validation and queueing (`queue:start`). */
export function startJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return apiPost("/queue/start", { job_id: jobId }, jobSchema, { signal });
}

/** Ask a running job to pause once its current stage finishes. */
export function pauseJob(jobId: string, signal?: AbortSignal): Promise<null> {
  return apiPost("/queue/pause", { job_id: jobId }, nullDataSchema, { signal });
}

/** Resume a paused job (`paused` -> `waiting`; ADR-0008's resumed event). */
export function resumeJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return apiPost("/queue/resume", { job_id: jobId }, jobSchema, { signal });
}

/** Cancel a job: immediately if only queued, cooperatively if running. */
export function cancelJob(jobId: string, signal?: AbortSignal): Promise<null> {
  return apiPost("/queue/cancel", { job_id: jobId }, nullDataSchema, { signal });
}

/** Manually requeue a failed job regardless of the retry policy. */
export function retryJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return apiPost("/queue/retry", { job_id: jobId }, jobSchema, { signal });
}
