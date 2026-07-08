import { useQuery } from "@tanstack/react-query";

import {
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
} from "@/services/transcript-service";

/**
 * Transcript server state (handbook part 06, "State Management": server
 * state in TanStack Query; ADR-0011). Read-only — the pipeline is the
 * transcript's only writer — so there are no mutations here, mirroring
 * `use-videos.ts`'s `useVideoAssets` query pattern (each row fetches its
 * own transcript data independently rather than threading it down).
 */

/** Base key for every transcript query, keyed by video id. */
export const TRANSCRIPTS_QUERY_KEY_PREFIX = ["transcripts"] as const;

/** Query key for one video's transcript list. */
export function transcriptsQueryKey(videoId: string) {
  return [...TRANSCRIPTS_QUERY_KEY_PREFIX, videoId] as const;
}

/**
 * Query a video's transcripts (ADR-0011: in practice at most one).
 * Disabled when `videoId` is falsy.
 */
export function useTranscripts(videoId: string) {
  return useQuery({
    queryKey: transcriptsQueryKey(videoId),
    queryFn: ({ signal }) => listTranscripts(videoId, signal),
    enabled: Boolean(videoId),
  });
}

/** Query key for one transcript's segments. */
export function transcriptSegmentsQueryKey(transcriptId: string) {
  return [...TRANSCRIPTS_QUERY_KEY_PREFIX, transcriptId, "segments"] as const;
}

/**
 * Query a transcript's ordered segments. Disabled when `transcriptId` is
 * `null` (no transcript to fetch segments for yet, or the disclosure is
 * collapsed).
 */
export function useTranscriptSegments(transcriptId: string | null) {
  return useQuery({
    queryKey: transcriptSegmentsQueryKey(transcriptId ?? "none"),
    queryFn: ({ signal }) => getTranscriptSegments(transcriptId as string, signal),
    enabled: transcriptId !== null,
  });
}

/** Query key for one transcript's speakers. */
export function transcriptSpeakersQueryKey(transcriptId: string) {
  return [...TRANSCRIPTS_QUERY_KEY_PREFIX, transcriptId, "speakers"] as const;
}

/**
 * Query a transcript's detected speakers (ADR-0012 "Speaker Analysis").
 * Disabled when `transcriptId` is `null` (no transcript to fetch
 * speakers for yet, or the disclosure is collapsed).
 */
export function useTranscriptSpeakers(transcriptId: string | null) {
  return useQuery({
    queryKey: transcriptSpeakersQueryKey(transcriptId ?? "none"),
    queryFn: ({ signal }) => getTranscriptSpeakers(transcriptId as string, signal),
    enabled: transcriptId !== null,
  });
}

/** Query key for one transcript's translations. */
export function transcriptTranslationsQueryKey(transcriptId: string) {
  return [...TRANSCRIPTS_QUERY_KEY_PREFIX, transcriptId, "translations"] as const;
}

/**
 * Query a transcript's segment translations (ADR-0013 "Translation
 * Engine"). Disabled when `transcriptId` is `null` (no transcript to
 * fetch translations for yet, or the disclosure is collapsed).
 */
export function useTranscriptTranslations(transcriptId: string | null) {
  return useQuery({
    queryKey: transcriptTranslationsQueryKey(transcriptId ?? "none"),
    queryFn: ({ signal }) =>
      getTranscriptTranslations(transcriptId as string, signal),
    enabled: transcriptId !== null,
  });
}

/** Query key for one transcript's TTS outputs. */
export function transcriptTtsOutputsQueryKey(transcriptId: string) {
  return [...TRANSCRIPTS_QUERY_KEY_PREFIX, transcriptId, "tts-outputs"] as const;
}

/**
 * Query a transcript's synthesized TTS outputs (ADR-0015
 * "Text-to-Speech"). Disabled when `transcriptId` is `null` (no
 * transcript to fetch outputs for yet, or the disclosure is collapsed).
 */
export function useTranscriptTtsOutputs(transcriptId: string | null) {
  return useQuery({
    queryKey: transcriptTtsOutputsQueryKey(transcriptId ?? "none"),
    queryFn: ({ signal }) =>
      getTranscriptTtsOutputs(transcriptId as string, signal),
    enabled: transcriptId !== null,
  });
}
