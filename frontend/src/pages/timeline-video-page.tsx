import { useParams } from "react-router-dom";

import { EditableSegmentList } from "@/components/timeline/editable-segment-list";
import { WaveformViewer } from "@/components/timeline/waveform-viewer";
import {
  useTranscriptSegments,
  useTranscriptSpeakers,
  useTranscriptTranslations,
  useTranscriptTtsOutputs,
  useTranscripts,
} from "@/hooks/use-transcripts";
import { useVideo, useVideoWaveform } from "@/hooks/use-videos";

/**
 * Phase 14 review workflow: one video's waveform plus its editable
 * segment list. Route: `/timeline/:videoId`, reached from `TimelinePage`
 * (the video list) or `VideoListItem`'s "Review & Edit" link. A video
 * whose job hasn't reached the `translation` stage yet legitimately has
 * no transcript/translations — an empty state, not an error, mirroring
 * every read hook's own "stage hasn't run yet" posture.
 */
export function TimelineVideoPage() {
  const { videoId } = useParams<{ videoId: string }>();
  const id = videoId ?? "";

  const videoQuery = useVideo(id);
  const waveformQuery = useVideoWaveform(id);
  const transcriptsQuery = useTranscripts(id);
  const transcript = transcriptsQuery.data?.[0];

  const segmentsQuery = useTranscriptSegments(transcript?.id ?? null);
  const speakersQuery = useTranscriptSpeakers(transcript?.id ?? null);
  const translationsQuery = useTranscriptTranslations(transcript?.id ?? null);
  const ttsOutputsQuery = useTranscriptTtsOutputs(transcript?.id ?? null);

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">
          {videoQuery.data?.filename ?? "Review"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Correct the Khmer translation and mark segments reviewed.
        </p>
      </header>
      {transcriptsQuery.isSuccess && transcript === undefined ? (
        <p className="text-sm text-muted-foreground">
          This video has no transcript yet — run it through the pipeline first.
        </p>
      ) : (
        <>
          {waveformQuery.data !== undefined && (
            <WaveformViewer
              peaks={waveformQuery.data}
              segments={segmentsQuery.data ?? []}
              speakers={speakersQuery.data ?? []}
            />
          )}
          <EditableSegmentList
            transcriptId={transcript?.id ?? ""}
            segments={segmentsQuery.data}
            speakers={speakersQuery.data}
            translations={translationsQuery.data}
            ttsOutputs={ttsOutputsQuery.data}
            isLoading={segmentsQuery.isLoading}
            isError={segmentsQuery.isError}
          />
        </>
      )}
    </section>
  );
}
