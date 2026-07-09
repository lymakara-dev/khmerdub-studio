import { z } from "zod";

/**
 * Payload/response schemas for the video import/library endpoints
 * (`/api/v1/videos`, handbook part 20; ADR-0009 batch import). Wire
 * fields use the backend's snake_case names; the schemas map them to
 * camelCase for the frontend, following the `projectSchema`/`jobSchema`
 * convention in `types/project.ts`/`types/queue.ts`.
 */

/**
 * A stored video as reported by `GET /videos` and `/videos/{id}` (part 19).
 * `job_id` (ADR-0010) is the video's linked job, created automatically at
 * import but not auto-started — nullable only for videos imported before
 * Phase 8 or a logged `create_job` failure at import time.
 */
export const videoSchema = z
  .object({
    id: z.string(),
    project_id: z.string(),
    filename: z.string(),
    width: z.number().int(),
    height: z.number().int(),
    fps: z.number(),
    duration_ms: z.number().int(),
    video_codec: z.string(),
    audio_codec: z.string().nullable(),
    checksum: z.string(),
    job_id: z.string().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    projectId: raw.project_id,
    filename: raw.filename,
    width: raw.width,
    height: raw.height,
    fps: raw.fps,
    durationMs: raw.duration_ms,
    videoCodec: raw.video_codec,
    audioCodec: raw.audio_codec,
    checksum: raw.checksum,
    jobId: raw.job_id,
  }));

export type Video = z.output<typeof videoSchema>;

/** Video list payload of `GET /api/v1/videos?project_id=`. */
export const videoListSchema = z.array(videoSchema);

/**
 * ADR-0009 import skip reason codes. Kept as named constants for labels
 * only — the schema below accepts any string (mirrors `ApiError.code`
 * and the queue `errorCode` fields) so an unrecognized future code is
 * still surfaced instead of failing validation.
 */
export const VIDEO_IMPORT_SKIP_CODES = ["INVALID_MEDIA", "DUPLICATE_VIDEO"] as const;

export type VideoImportSkipCode = (typeof VIDEO_IMPORT_SKIP_CODES)[number];

const SKIP_CODE_LABELS: Readonly<Record<string, string>> = {
  INVALID_MEDIA: "Invalid or corrupt media",
  DUPLICATE_VIDEO: "Already imported",
};

/** Human-readable label for an ADR-0009 import skip code. */
export function skipCodeLabel(code: string): string {
  return SKIP_CODE_LABELS[code] ?? code;
}

/** One rejected path from an import batch (ADR-0009). */
export const videoImportSkipSchema = z.object({
  path: z.string(),
  code: z.string(),
  message: z.string(),
});

export type VideoImportSkip = z.output<typeof videoImportSkipSchema>;

export const videoImportSkipListSchema = z.array(videoImportSkipSchema);

/** Result of `POST /videos/import` (ADR-0009 partial success). */
export const videoImportResponseSchema = z.object({
  imported: z.array(videoSchema),
  skipped: videoImportSkipListSchema,
});

export type VideoImportResponse = z.output<typeof videoImportResponseSchema>;

/**
 * One asset record of `GET /videos/{id}/assets` (ADR-0010's "Asset
 * delivery to the renderer"). `content_base64` is the raw file bytes,
 * base64-encoded uniformly for every `asset_type` — the frontend decodes
 * it per type (a `data:image/jpeg` URL for `thumbnail`, `JSON.parse` of
 * the decoded text for `waveform`). `asset_type` is kept as a free string
 * (mirroring `videoImportSkipSchema`'s `code` field) rather than a closed
 * enum, so a future asset type the backend's `assets` table already
 * allows (`subtitle`, `preview`) is still surfaced instead of failing
 * validation.
 */
export const videoAssetSchema = z
  .object({
    id: z.string(),
    asset_type: z.string(),
    content_base64: z.string(),
  })
  .transform((raw) => ({
    id: raw.id,
    assetType: raw.asset_type,
    contentBase64: raw.content_base64,
  }));

export type VideoAsset = z.output<typeof videoAssetSchema>;

/** Asset list payload of `GET /videos/{id}/assets`; empty when none exist yet. */
export const videoAssetListSchema = z.array(videoAssetSchema);

/**
 * ADR-0010's waveform asset payload: JSON peaks at a fixed bucket count
 * (1000), decoded from a `waveform`-type `VideoAsset.contentBase64`.
 * Chosen over a fixed-resolution image so it can redraw at arbitrary
 * zoom levels (Phase 14's `WaveformViewer`, an SVG renderer).
 */
export const waveformPeaksSchema = z.object({
  sampleRate: z.number(),
  durationMs: z.number(),
  peaks: z.array(z.tuple([z.number(), z.number()])),
});

export type WaveformPeaks = z.output<typeof waveformPeaksSchema>;
