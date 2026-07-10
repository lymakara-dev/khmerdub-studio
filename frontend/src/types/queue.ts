import { z } from "zod";

/**
 * Payload schemas for the queue/jobs endpoints (`/api/v1/queue`,
 * `/api/v1/jobs`, handbook part 20; ADR-0008 vocabularies). Wire fields use
 * the backend's snake_case names; the schemas map them to camelCase for
 * the frontend, following the `projectSchema` convention.
 */

/** ADR-0008 canonical job status vocabulary (`jobs.status`). */
export const JOB_STATUSES = [
  "created",
  "validating",
  "waiting",
  "running",
  "paused",
  "completed",
  "failed",
  "cancelled",
] as const;

export const jobStatusSchema = z.enum(JOB_STATUSES);

export type JobStatus = z.infer<typeof jobStatusSchema>;

/** Statuses that no longer change and accept no queue actions. */
export const TERMINAL_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  "completed",
  "cancelled",
]);

/** ADR-0008 canonical pipeline stage vocabulary (part 10 order). */
export const STAGES = [
  "validate",
  "extract_audio",
  "speech_recognition",
  "speaker_detection",
  "translation",
  "tts",
  "audio_alignment",
  "rendering",
  "export",
] as const;

export const stageSchema = z.enum(STAGES);

export type Stage = z.infer<typeof stageSchema>;

/**
 * ADR-0008 priority encoding on the integer `jobs.priority` column. The
 * encoding is intentionally spaced to allow future levels, so the schema
 * accepts any integer rather than a closed enum; {@link priorityLabel}
 * falls back gracefully for values outside the four named levels.
 */
export const prioritySchema = z.number().int();

const PRIORITY_LABELS: Readonly<Record<number, string>> = {
  0: "Low",
  10: "Normal",
  20: "High",
  30: "Critical",
};

/** Human-readable label for an ADR-0008 priority integer. */
export function priorityLabel(priority: number): string {
  return PRIORITY_LABELS[priority] ?? `Priority ${priority}`;
}

/** Human-readable label for an ADR-0008 stage string. */
export function stageLabel(stage: string): string {
  return stage
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

/** Human-readable label for an ADR-0008 status string. */
export function statusLabel(status: string): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

/** A stored job as reported by `GET /api/v1/jobs` and `/jobs/{id}` (part 19). */
export const jobSchema = z
  .object({
    id: z.string(),
    video_id: z.string(),
    status: jobStatusSchema,
    stage: stageSchema,
    progress: z.number(),
    priority: prioritySchema,
    retry_count: z.number().int(),
    error_code: z.string().nullable(),
    error_message: z.string().nullable(),
    created_at: z.string().nullable(),
    updated_at: z.string().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    videoId: raw.video_id,
    status: raw.status,
    stage: raw.stage,
    progress: raw.progress,
    priority: raw.priority,
    retryCount: raw.retry_count,
    errorCode: raw.error_code,
    errorMessage: raw.error_message,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  }));

export type Job = z.output<typeof jobSchema>;

/** Job list payload of `GET /api/v1/jobs`, ordered by creation time. */
export const jobListSchema = z.array(jobSchema);

/** One stage checkpoint of `GET /api/v1/jobs/{id}/stages` (part 19). */
export const jobStageSchema = z
  .object({
    stage: stageSchema,
    completed: z.boolean(),
    duration_ms: z.number().int().nullable(),
    metadata_json: z.string().nullable(),
    created_at: z.string().nullable(),
    updated_at: z.string().nullable(),
  })
  .transform((raw) => ({
    stage: raw.stage,
    completed: raw.completed,
    durationMs: raw.duration_ms,
    metadataJson: raw.metadata_json,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  }));

export type JobStage = z.output<typeof jobStageSchema>;

export const jobStageListSchema = z.array(jobStageSchema);

/**
 * One render record of `GET /api/v1/jobs/{id}/render-jobs` (part 19,
 * render_jobs; ADR-0016 "Read API and frontend surface"). Metadata only —
 * deliberately NOT ADR-0010's base64 asset convention: a rendered MP4 is
 * far too large to ship over IPC. `outputPath` is an application-managed
 * path under the app's own data directory, returned so the user can find
 * the rendered file on disk.
 */
export const renderJobSchema = z
  .object({
    id: z.string(),
    job_id: z.string(),
    encoder: z.string(),
    preset: z.string(),
    output_path: z.string(),
    completed: z.boolean(),
    render_duration_ms: z.number().int().nullable(),
    created_at: z.string().nullable(),
    updated_at: z.string().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    jobId: raw.job_id,
    encoder: raw.encoder,
    preset: raw.preset,
    outputPath: raw.output_path,
    completed: raw.completed,
    renderDurationMs: raw.render_duration_ms,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  }));

export type RenderJob = z.output<typeof renderJobSchema>;

/** Render-record list payload, ordered by creation time. */
export const renderJobListSchema = z.array(renderJobSchema);

/** One synthesized log entry of `GET /api/v1/jobs/{id}/logs`. */
export const jobLogSchema = z.object({
  timestamp: z.string(),
  level: z.string(),
  stage: stageSchema.nullable(),
  message: z.string(),
});

export type JobLog = z.output<typeof jobLogSchema>;

export const jobLogListSchema = z.array(jobLogSchema);

/** Queue occupancy snapshot of `GET /api/v1/queue/status` (part 20). */
export const queueStatusSchema = z
  .object({
    counts_by_status: z.record(z.string(), z.number()),
    running_job_ids: z.record(z.string(), z.array(z.string())),
    waiting_count: z.number().int(),
  })
  .transform((raw) => ({
    countsByStatus: raw.counts_by_status,
    runningJobIds: raw.running_job_ids,
    waitingCount: raw.waiting_count,
  }));

export type QueueStatus = z.output<typeof queueStatusSchema>;

/**
 * The part 20 Progress Payload carried by the `progress.updated` IPC
 * event. Unlike the REST payloads above this one already arrives
 * camelCase (see `ProgressPayload.to_event_payload` on the backend), so no
 * transform is needed.
 */
export const progressPayloadSchema = z.object({
  jobId: z.string(),
  stage: stageSchema,
  percentage: z.number(),
  elapsedMs: z.number().int(),
  etaMs: z.number().int().nullable(),
  provider: z.string().nullable(),
  status: jobStatusSchema,
});

export type ProgressPayload = z.output<typeof progressPayloadSchema>;

/** One queue action a job row may offer, per the ADR-0008 status machine. */
export type JobAction = "start" | "pause" | "resume" | "cancel" | "retry";

/**
 * Queue actions legal for a job in the given status (mirrors the backend
 * state machine's transition table, `backend/app/domain/state_machine.py`,
 * restricted to the five actions the queue IPC surface exposes):
 *
 * - `start` only from `created` (`queue:start` drives created -> waiting).
 * - `pause` only from `running`.
 * - `resume` only from `paused` (`paused -> waiting`).
 * - `retry` only from `failed` (manual requeue regardless of policy).
 * - `cancel` from every non-terminal status (`created`, `validating`,
 *   `waiting`, `running`, `paused`, `failed`); `completed`/`cancelled`
 *   accept no further actions.
 */
export function availableJobActions(status: JobStatus): readonly JobAction[] {
  switch (status) {
    case "created":
      return ["start", "cancel"];
    case "validating":
    case "waiting":
      return ["cancel"];
    case "running":
      return ["pause", "cancel"];
    case "paused":
      return ["resume", "cancel"];
    case "failed":
      return ["retry", "cancel"];
    case "completed":
    case "cancelled":
      return [];
  }
}

/**
 * Minimal shape shared by the other seven read-only queue IPC events
 * (`queue.updated`, `job.*`, `stage.*`). Every one of the part 20 events
 * carries at least the affected job id; extra fields vary per event and
 * are not required for cache invalidation, so they are left unvalidated
 * here rather than duplicating a schema per event name.
 */
export const queueEventSchema = z.object({
  jobId: z.string(),
});

export type QueueEvent = z.output<typeof queueEventSchema>;
