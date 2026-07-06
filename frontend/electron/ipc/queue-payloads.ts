/**
 * Payload validation for the queue/job IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types, UUIDs, enum values).
 *
 * Pure functions with no Electron dependency, mirroring the validation
 * style of `./project-payloads.ts`. Every rejection carries a
 * machine-readable kebab-case reason; reasons never include the offending
 * values (part 15).
 */

/** Outcome of one payload check: the typed value or a rejection reason. */
export type PayloadCheck<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: string };

/** Backend job ids are UUIDs (part 20, Validation: UUIDs). */
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * ADR-0008 canonical job status vocabulary — the only legal values for
 * the `backend:list-jobs` status filter (`GET /api/v1/jobs?status=`).
 */
const JOB_STATUS_VALUES: readonly string[] = [
  "created",
  "validating",
  "waiting",
  "running",
  "paused",
  "completed",
  "failed",
  "cancelled",
];

function rejected<T>(reason: string): PayloadCheck<T> {
  return { ok: false, reason };
}

/**
 * Validate a single job-id argument (`[jobId]`): the five queue action
 * channels and `backend:get-job`/`backend:get-job-logs`/
 * `backend:get-job-stages`.
 */
export function checkJobIdArgs(args: readonly unknown[]): PayloadCheck<string> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (typeof candidate !== "string" || !UUID_PATTERN.test(candidate)) {
    return rejected("id-not-uuid");
  }
  return { ok: true, value: candidate };
}

/**
 * Validate `backend:list-jobs` arguments: no argument, or one optional
 * ADR-0008 status filter string.
 */
export function checkListJobsArgs(
  args: readonly unknown[],
): PayloadCheck<string | undefined> {
  if (args.length === 0) {
    return { ok: true, value: undefined };
  }
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (typeof candidate !== "string" || !JOB_STATUS_VALUES.includes(candidate)) {
    return rejected("status-invalid");
  }
  return { ok: true, value: candidate };
}
