import { apiGet, apiPatch } from "@/services/api-client";
import {
  speakerListSchema,
  transcriptListSchema,
  transcriptSchema,
  transcriptSegmentListSchema,
  translationListSchema,
  translationSchema,
  ttsOutputListSchema,
  type Speaker,
  type Transcript,
  type TranscriptSegment,
  type Translation,
  type TtsOutput,
} from "@/types/transcript";

/**
 * Service functions for the transcript data plane (`/api/v1/transcripts`,
 * handbook part 20; ADR-0011 "Transcript read API"). Mirrors
 * `video-service.ts`: every function goes through the transport-agnostic
 * `apiGet`/`apiPatch` helpers, which route over IPC inside Electron (see
 * the `ipc-client.ts` route table) and fall back to direct HTTP in a
 * plain browser or test. Mostly read-only — the pipeline is the writer
 * for everything except translations — Phase 14 adds `updateTranslation`
 * for the review workflow's text-correction/mark-reviewed mutation.
 */

/**
 * List a video's transcripts (ADR-0011: in practice at most one — the
 * stage worker replaces rather than appends). Empty array when the
 * video's job hasn't reached `speech_recognition` yet, or the video is
 * silent. Throws `VIDEO_NOT_FOUND` for an unknown video id.
 */
export function listTranscripts(
  videoId: string,
  signal?: AbortSignal,
): Promise<Transcript[]> {
  return apiGet(`/transcripts?video_id=${videoId}`, transcriptListSchema, {
    signal,
  });
}

/**
 * Fetch a single transcript record. Throws `TRANSCRIPT_NOT_FOUND` for an
 * unknown transcript id.
 */
export function getTranscript(
  transcriptId: string,
  signal?: AbortSignal,
): Promise<Transcript> {
  return apiGet(`/transcripts/${transcriptId}`, transcriptSchema, { signal });
}

/**
 * Fetch a transcript's ordered segments (by `sequence`). `speakerId` is
 * always `null` until Phase 10 (Speaker Analysis) runs. Throws
 * `TRANSCRIPT_NOT_FOUND` for an unknown transcript id.
 */
export function getTranscriptSegments(
  transcriptId: string,
  signal?: AbortSignal,
): Promise<TranscriptSegment[]> {
  return apiGet(
    `/transcripts/${transcriptId}/segments`,
    transcriptSegmentListSchema,
    { signal },
  );
}

/**
 * Fetch a transcript's detected speakers (ADR-0012 "Speaker Analysis"),
 * ordered by label. Empty array when the `speaker_detection` stage
 * hasn't run yet. Throws `TRANSCRIPT_NOT_FOUND` for an unknown
 * transcript id.
 */
export function getTranscriptSpeakers(
  transcriptId: string,
  signal?: AbortSignal,
): Promise<Speaker[]> {
  return apiGet(`/transcripts/${transcriptId}/speakers`, speakerListSchema, {
    signal,
  });
}

/**
 * Fetch a transcript's segment translations (ADR-0013 "Translation
 * Engine"). Empty array when the `translation` stage hasn't run yet.
 * Throws `TRANSCRIPT_NOT_FOUND` for an unknown transcript id.
 */
export function getTranscriptTranslations(
  transcriptId: string,
  signal?: AbortSignal,
): Promise<Translation[]> {
  return apiGet(
    `/transcripts/${transcriptId}/translations`,
    translationListSchema,
    { signal },
  );
}

/**
 * Fetch a transcript's synthesized TTS outputs (ADR-0015
 * "Text-to-Speech"). Empty array when the `tts` stage hasn't run yet.
 * Throws `TRANSCRIPT_NOT_FOUND` for an unknown transcript id.
 */
export function getTranscriptTtsOutputs(
  transcriptId: string,
  signal?: AbortSignal,
): Promise<TtsOutput[]> {
  return apiGet(
    `/transcripts/${transcriptId}/tts-outputs`,
    ttsOutputListSchema,
    { signal },
  );
}

/**
 * Correct a segment's Khmer translation or mark it reviewed (Phase 14
 * review workflow). Editing `translatedText` deletes the segment's
 * existing TTS output server-side — the caller should also invalidate
 * TTS-outputs queries (see `useUpdateTranslation`). Throws
 * `TRANSLATION_NOT_FOUND` for an unknown id, `VALIDATION_ERROR` for a
 * blank `translatedText`.
 */
export function updateTranslation(
  translationId: string,
  updates: { translatedText?: string; reviewed?: boolean },
  signal?: AbortSignal,
): Promise<Translation> {
  return apiPatch(
    `/transcripts/translations/${translationId}`,
    {
      ...(updates.translatedText !== undefined
        ? { translated_text: updates.translatedText }
        : {}),
      ...(updates.reviewed !== undefined ? { reviewed: updates.reviewed } : {}),
    },
    translationSchema,
    { signal },
  );
}
