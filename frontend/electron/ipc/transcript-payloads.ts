/**
 * Payload validation for the transcript IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types, UUIDs; ADR-0011 "Transcript read API").
 *
 * Pure functions with no Electron dependency, mirroring the validation
 * style of `./queue-payloads.ts` and `./video-payloads.ts`. Every
 * rejection carries a machine-readable kebab-case reason; reasons never
 * include the offending values (part 15).
 */

/** Outcome of one payload check: the typed value or a rejection reason. */
export type PayloadCheck<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: string };

/** Backend transcript/video ids are UUIDs (part 20, Validation: UUIDs). */
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function rejected<T>(reason: string): PayloadCheck<T> {
  return { ok: false, reason };
}

/**
 * Validate a single transcript-id argument (`[transcriptId]`) for
 * `transcript:get` and `transcript:get-segments`.
 */
export function checkTranscriptIdArgs(
  args: readonly unknown[],
): PayloadCheck<string> {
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
 * Validate the single required video-id argument for `transcript:list`
 * (`GET /transcripts?video_id=` — the query parameter is required per
 * ADR-0011).
 */
export function checkListTranscriptsArgs(
  args: readonly unknown[],
): PayloadCheck<string> {
  return checkTranscriptIdArgs(args);
}
