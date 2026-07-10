import { z } from "zod";

/**
 * Payload/response schemas for the user export endpoint
 * (`POST /api/v1/videos/{id}/export`, handbook part 20; ADR-0018). Wire
 * fields use the backend's snake_case names; the schemas map them to
 * camelCase for the frontend, following the `videoSchema` convention in
 * `types/video.ts`.
 */

/**
 * The seven ADR-0018 user-export deliverables, in the display order the
 * ExportPage offers them: a copy of the rendered MP4, MOV/MKV remuxes
 * (`-c copy`, never re-encoded), WAV/MP3 dub-audio extractions, and
 * copies of the export stage's subtitle files.
 */
export const EXPORT_ARTIFACTS = [
  "mp4",
  "mov",
  "mkv",
  "wav",
  "mp3",
  "srt",
  "vtt",
] as const;

export const exportArtifactSchema = z.enum(EXPORT_ARTIFACTS);

export type ExportArtifact = z.infer<typeof exportArtifactSchema>;

/** The artifacts whose output depends on the chosen subtitle mode. */
export const SUBTITLE_ARTIFACTS: ReadonlySet<ExportArtifact> = new Set([
  "srt",
  "vtt",
]);

/**
 * ADR-0018's three subtitle content modes (parts 09/22): the original
 * transcript text, the Khmer translation, or both lines per cue. Only
 * relevant when an `srt`/`vtt` artifact is requested; the backend
 * defaults to `khmer`.
 */
export const SUBTITLE_MODES = ["original", "khmer", "bilingual"] as const;

export const subtitleModeSchema = z.enum(SUBTITLE_MODES);

export type SubtitleMode = z.infer<typeof subtitleModeSchema>;

/** Human-readable label for an ADR-0018 subtitle mode. */
export function subtitleModeLabel(mode: SubtitleMode): string {
  return mode.charAt(0).toUpperCase() + mode.slice(1);
}

/**
 * The renderer-side export request (camelCase; mapped to the snake_case
 * wire body by the service layer). `subtitleMode` picks which of the
 * export stage's mode-named files the `srt`/`vtt` artifacts copy.
 */
export interface VideoExportRequest {
  readonly destinationPath: string;
  readonly artifacts: readonly ExportArtifact[];
  readonly subtitleMode: SubtitleMode;
}

/**
 * One requested artifact's outcome (ADR-0009's per-item posture).
 * `artifact` is kept as a free string (mirroring `videoImportSkipSchema`'s
 * `code`) so a future artifact name is still surfaced instead of failing
 * validation. `overwritten` reports that an existing file of the same
 * name in the destination was replaced (ADR-0018's documented overwrite
 * semantics); `reason` is a short failure explanation, null on success.
 * Every wire field is already a single lowercase word, so no
 * snake_case→camelCase transform is needed (unlike `videoSchema`).
 */
export const exportArtifactResultSchema = z.object({
  artifact: z.string(),
  success: z.boolean(),
  filename: z.string(),
  overwritten: z.boolean(),
  reason: z.string().nullable(),
});

export type ExportArtifactResult = z.output<typeof exportArtifactResultSchema>;

/**
 * Result of `POST /videos/{id}/export`: one outcome per requested
 * artifact, in request order (ADR-0009 partial success — this never
 * throws for a per-artifact failure, only for a request-level one:
 * 404 `VIDEO_NOT_FOUND`, 409 `EXPORT_NOT_READY`, 422
 * `EXPORT_DESTINATION_INVALID`).
 */
export const videoExportResponseSchema = z.object({
  artifacts: z.array(exportArtifactResultSchema),
});

export type VideoExportResponse = z.output<typeof videoExportResponseSchema>;
