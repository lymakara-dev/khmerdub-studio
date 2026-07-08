import { z } from "zod";

/**
 * Payload/response schemas for the transcript read endpoints
 * (`/api/v1/transcripts`, handbook part 20; ADR-0011 "Transcript read
 * API"). Wire fields use the backend's snake_case names; the schemas map
 * them to camelCase for the frontend, following the `videoSchema`
 * convention in `types/video.ts`. There are no write schemas here — the
 * pipeline is the transcript's only writer (ADR-0011), so the frontend
 * is read-only.
 */

/**
 * A stored transcript as reported by `GET /transcripts` and
 * `/transcripts/{id}` (part 19). `confidence` is the mean segment
 * confidence and is nullable (ADR-0011 stage semantics: absent when the
 * provider reports none).
 */
export const transcriptSchema = z
  .object({
    id: z.string(),
    video_id: z.string(),
    provider: z.string(),
    language: z.string(),
    confidence: z.number().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    videoId: raw.video_id,
    provider: raw.provider,
    language: raw.language,
    confidence: raw.confidence,
  }));

export type Transcript = z.output<typeof transcriptSchema>;

/**
 * Transcript list payload of `GET /api/v1/transcripts?video_id=`. Empty
 * when the video has no transcript yet (its job hasn't reached
 * `speech_recognition`, or the video is silent — ADR-0011).
 */
export const transcriptListSchema = z.array(transcriptSchema);

/**
 * One ordered transcript segment as reported by
 * `GET /transcripts/{id}/segments` (part 19). `speaker_id` is always
 * `null` until Phase 10 (Speaker Analysis) runs; `confidence` is
 * nullable, mirroring `transcriptSchema`.
 */
export const transcriptSegmentSchema = z
  .object({
    id: z.string(),
    sequence: z.number().int(),
    start_ms: z.number().int(),
    end_ms: z.number().int(),
    text: z.string(),
    speaker_id: z.string().nullable(),
    confidence: z.number().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    sequence: raw.sequence,
    startMs: raw.start_ms,
    endMs: raw.end_ms,
    text: raw.text,
    speakerId: raw.speaker_id,
    confidence: raw.confidence,
  }));

export type TranscriptSegment = z.output<typeof transcriptSegmentSchema>;

/** Segment list payload of `GET /transcripts/{id}/segments`, ordered by sequence. */
export const transcriptSegmentListSchema = z.array(transcriptSegmentSchema);

/**
 * One detected speaker as reported by `GET /transcripts/{id}/speakers`
 * (ADR-0012 "Speaker Analysis"). `estimatedGender` is `"male"`,
 * `"female"`, `"unknown"`, or `null` (the graceful single-speaker
 * fallback when diarization is unavailable). `confidence` is nullable,
 * mirroring `transcriptSchema`/`transcriptSegmentSchema`.
 */
export const speakerSchema = z
  .object({
    id: z.string(),
    label: z.string(),
    estimated_gender: z.enum(["male", "female", "unknown"]).nullable(),
    confidence: z.number().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    label: raw.label,
    estimatedGender: raw.estimated_gender,
    confidence: raw.confidence,
  }));

export type Speaker = z.output<typeof speakerSchema>;

/**
 * Speaker list payload of `GET /transcripts/{id}/speakers`, ordered by
 * label. Empty array when the `speaker_detection` stage hasn't run yet.
 */
export const speakerListSchema = z.array(speakerSchema);

/**
 * One segment's Khmer translation as reported by
 * `GET /transcripts/{id}/translations` (ADR-0013 "Translation Engine").
 * `segmentId` pairs the translation with one `TranscriptSegment.id`.
 * `glossaryVersion` is nullable (no glossary applied); everything else is
 * required — the `translation` stage always writes a complete row.
 */
export const translationSchema = z
  .object({
    id: z.string(),
    segment_id: z.string(),
    source_text: z.string(),
    translated_text: z.string(),
    provider: z.string(),
    reviewed: z.boolean(),
    glossary_version: z.string().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    segmentId: raw.segment_id,
    sourceText: raw.source_text,
    translatedText: raw.translated_text,
    provider: raw.provider,
    reviewed: raw.reviewed,
    glossaryVersion: raw.glossary_version,
  }));

export type Translation = z.output<typeof translationSchema>;

/**
 * Translation list payload of `GET /transcripts/{id}/translations`.
 * Empty array when the `translation` stage hasn't run yet.
 */
export const translationListSchema = z.array(translationSchema);

/**
 * One segment's synthesized Khmer audio as reported by
 * `GET /transcripts/{id}/tts-outputs` (ADR-0015 "Text-to-Speech").
 * `segmentId` pairs the output with one `TranscriptSegment.id`.
 * `contentBase64` is a uniform base64 encoding of the raw WAV bytes,
 * reusing ADR-0010's established asset-delivery convention.
 */
export const ttsOutputSchema = z
  .object({
    id: z.string(),
    segment_id: z.string(),
    duration_ms: z.number().int(),
    content_base64: z.string(),
  })
  .transform((raw) => ({
    id: raw.id,
    segmentId: raw.segment_id,
    durationMs: raw.duration_ms,
    contentBase64: raw.content_base64,
  }));

export type TtsOutput = z.output<typeof ttsOutputSchema>;

/**
 * TTS output list payload of `GET /transcripts/{id}/tts-outputs`. Empty
 * array when the `tts` stage hasn't run yet.
 */
export const ttsOutputListSchema = z.array(ttsOutputSchema);
