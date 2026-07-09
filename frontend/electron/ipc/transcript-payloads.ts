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

import type { TranslationUpdatePayload } from "./contract";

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

/** Validated `transcript:update-translation` arguments. */
export interface UpdateTranslationArgs {
  readonly translationId: string;
  readonly updates: TranslationUpdatePayload;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Validate `[translationId, updates]` for `transcript:update-translation`
 * (Phase 14 review workflow). Mirrors `project-payloads.ts`'s
 * `checkUpdateBody` shape: unknown fields rejected, blank text rejected,
 * `reviewed` must be boolean when present.
 */
export function checkUpdateTranslationArgs(
  args: readonly unknown[],
): PayloadCheck<UpdateTranslationArgs> {
  if (args.length !== 2) {
    return rejected("argument-count");
  }
  const id = checkTranscriptIdArgs(args.slice(0, 1));
  if (!id.ok) {
    return rejected("id-not-uuid");
  }
  const candidate = args[1];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  const body: { translated_text?: string; reviewed?: boolean } = {};
  for (const [key, value] of Object.entries(candidate)) {
    switch (key) {
      case "translated_text":
        if (typeof value !== "string" || value.trim().length === 0) {
          return rejected("translated-text-invalid");
        }
        body.translated_text = value;
        break;
      case "reviewed":
        if (typeof value !== "boolean") {
          return rejected("reviewed-invalid");
        }
        body.reviewed = value;
        break;
      default:
        return rejected("unexpected-field");
    }
  }
  return { ok: true, value: { translationId: id.value, updates: body } };
}
