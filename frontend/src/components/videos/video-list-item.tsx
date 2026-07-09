import { ChevronDown, ChevronRight, Clapperboard, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useJob } from "@/hooks/use-queue";
import {
  useTranscriptSegments,
  useTranscriptSpeakers,
  useTranscriptTranslations,
  useTranscriptTtsOutputs,
  useTranscripts,
} from "@/hooks/use-transcripts";
import { useVideoAssets } from "@/hooks/use-videos";
import { statusLabel } from "@/types/queue";
import type {
  Speaker,
  TranscriptSegment,
  Translation,
  TtsOutput,
} from "@/types/transcript";
import type { Video } from "@/types/video";
import { cn } from "@/utils/cn";

/**
 * One row of the video library list (handbook parts 13/21, Video
 * Preview / Video Player metadata; ADR-0010; ADR-0011; ADR-0012). Purely
 * presentational (part 21: no business logic inside presentation
 * components) except for the internal reads below — the page owns the
 * delete workflow, but per-video thumbnail/job-status/transcript data is
 * fetched independently by each row rather than threaded down as props,
 * matching ADR-0010's accepted per-video request-count cost. The
 * transcript disclosure renders only when a transcript exists (ADR-0011
 * "Frontend scope") — no empty section clutters rows whose job hasn't
 * reached `speech_recognition` yet. Each segment additionally shows its
 * speaker's label and estimated gender when the `speaker_detection`
 * stage has assigned one (ADR-0012 "Frontend"), its Khmer translation
 * when the `translation` stage has produced one (ADR-0013 "API/frontend"),
 * and an inline audio player when the `tts` stage has synthesized that
 * segment's Khmer speech (ADR-0015 "API/frontend") — still read-only.
 * A "Review & Edit" link into Phase 14's `/timeline/:videoId` page is
 * the only mutation entry point from this row; the row itself stays
 * presentational.
 */

interface VideoListItemProps {
  readonly video: Video;
  readonly onDelete: (video: Video) => void;
}

/**
 * Job status badge colors (ADR-0008 status vocabulary). Mirrors
 * `components/queue/job-row.tsx`'s `STATUS_STYLES` so the same status
 * reads the same way on both the Queue page and here; kept as a small
 * local copy rather than a cross-feature import between `videos/` and
 * `queue/` components.
 */
const JOB_STATUS_STYLES: Readonly<Record<string, string>> = {
  created: "bg-muted text-muted-foreground",
  validating: "bg-info/10 text-info",
  waiting: "bg-info/10 text-info",
  running: "bg-primary/10 text-primary",
  paused: "bg-warning/10 text-warning",
  completed: "bg-success/10 text-success",
  failed: "bg-destructive/10 text-destructive",
  cancelled: "bg-muted text-muted-foreground",
};

export function VideoListItem({ video, onDelete }: VideoListItemProps) {
  const assetsQuery = useVideoAssets(video.id);
  const jobQuery = useJob(video.jobId);
  const transcriptsQuery = useTranscripts(video.id);
  const [transcriptExpanded, setTranscriptExpanded] = useState(false);

  const thumbnail = assetsQuery.data?.find(
    (asset) => asset.assetType === "thumbnail",
  );
  const job = jobQuery.data;
  // ADR-0011 / Phase 9 WP-4 ruling: a video has at most one transcript in
  // practice — the speech_recognition stage worker replaces rather than
  // appends on retry — so the first list entry is treated as canonical,
  // the same "first of the list is canonical" posture as `video.jobId`.
  const transcript = transcriptsQuery.data?.[0];
  const segmentsQuery = useTranscriptSegments(
    transcriptExpanded && transcript !== undefined ? transcript.id : null,
  );
  const speakersQuery = useTranscriptSpeakers(
    transcriptExpanded && transcript !== undefined ? transcript.id : null,
  );
  const translationsQuery = useTranscriptTranslations(
    transcriptExpanded && transcript !== undefined ? transcript.id : null,
  );
  const ttsOutputsQuery = useTranscriptTtsOutputs(
    transcriptExpanded && transcript !== undefined ? transcript.id : null,
  );

  return (
    <li className="flex flex-col gap-3 rounded-lg border bg-background p-4">
      <div className="flex items-center gap-4">
        {thumbnail !== undefined ? (
          <img
            src={`data:image/jpeg;base64,${thumbnail.contentBase64}`}
            alt=""
            className="size-16 shrink-0 rounded-md border object-cover"
          />
        ) : (
          <div
            aria-hidden="true"
            className="flex size-16 shrink-0 items-center justify-center rounded-md border bg-accent/30"
          >
            <Clapperboard className="size-6 text-muted-foreground" />
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="truncate text-sm font-medium">{video.filename}</span>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <span>
              {video.width}×{video.height}
            </span>
            <span>{formatDuration(video.durationMs)}</span>
            <span>{video.fps.toFixed(2)} fps</span>
            <span>
              {video.videoCodec}
              {video.audioCodec !== null ? ` / ${video.audioCodec}` : ""}
            </span>
          </div>
          {job !== undefined && (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={cn(
                  "w-fit shrink-0 rounded-full px-2 py-0.5 text-xs font-medium",
                  JOB_STATUS_STYLES[job.status] ?? "bg-muted text-muted-foreground",
                )}
              >
                {statusLabel(job.status)}
              </span>
              <Link
                to="/queue"
                className="text-xs font-medium text-primary hover:underline"
              >
                View in Queue
              </Link>
            </div>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label={`Delete ${video.filename}`}
            className="text-destructive hover:text-destructive"
            onClick={() => onDelete(video)}
          >
            <Trash2 aria-hidden="true" />
          </Button>
        </div>
      </div>
      {transcript !== undefined && (
        <div className="flex flex-col gap-2">
          <Button
            size="sm"
            variant="ghost"
            className="w-fit gap-1 px-2 text-xs font-medium text-muted-foreground hover:text-foreground"
            aria-expanded={transcriptExpanded}
            onClick={() => setTranscriptExpanded((expanded) => !expanded)}
          >
            {transcriptExpanded ? (
              <ChevronDown aria-hidden="true" className="size-3.5" />
            ) : (
              <ChevronRight aria-hidden="true" className="size-3.5" />
            )}
            Transcript ({transcript.language})
          </Button>
          <Link
            to={`/timeline/${video.id}`}
            className="w-fit text-xs font-medium text-primary hover:underline"
          >
            Review & Edit
          </Link>
          {transcriptExpanded && (
            <TranscriptSegmentList
              segments={segmentsQuery.data}
              speakers={speakersQuery.data}
              translations={translationsQuery.data}
              ttsOutputs={ttsOutputsQuery.data}
              isLoading={segmentsQuery.isLoading}
              isError={segmentsQuery.isError}
            />
          )}
        </div>
      )}
    </li>
  );
}

interface TranscriptSegmentListProps {
  readonly segments: TranscriptSegment[] | undefined;
  readonly speakers: Speaker[] | undefined;
  readonly translations: Translation[] | undefined;
  readonly ttsOutputs: TtsOutput[] | undefined;
  readonly isLoading: boolean;
  readonly isError: boolean;
}

/**
 * Read-only transcript segment list (ADR-0011 "Frontend scope": a
 * minimal read-only view — timestamps, text, confidence only. ADR-0012
 * extends this with each segment's speaker label and estimated gender;
 * ADR-0013 further extends this with each segment's Khmer translation,
 * kept just as minimal — plain text, no color-coding beyond a small
 * visual distinction from the original text, no interactivity; ADR-0015
 * further extends this with an inline native `<audio controls>` player
 * per segment that has a synthesized TTS output — still no editing,
 * "mark as reviewed", re-synthesis, or voice-selection UI, all later-
 * phase concerns).
 */
function TranscriptSegmentList({
  segments,
  speakers,
  translations,
  ttsOutputs,
  isLoading,
  isError,
}: TranscriptSegmentListProps) {
  if (isLoading) {
    return (
      <p className="pl-2 text-xs text-muted-foreground">Loading transcript…</p>
    );
  }
  if (isError) {
    return (
      <p className="pl-2 text-xs text-destructive">
        Failed to load the transcript.
      </p>
    );
  }
  if (segments === undefined || segments.length === 0) {
    return (
      <p className="pl-2 text-xs text-muted-foreground">
        This transcript has no segments.
      </p>
    );
  }
  const speakersById = new Map((speakers ?? []).map((speaker) => [speaker.id, speaker]));
  const translationsBySegmentId = new Map(
    (translations ?? []).map((translation) => [translation.segmentId, translation]),
  );
  const ttsOutputsBySegmentId = new Map(
    (ttsOutputs ?? []).map((ttsOutput) => [ttsOutput.segmentId, ttsOutput]),
  );
  return (
    <ol className="flex max-h-64 flex-col gap-2 overflow-y-auto rounded-md border bg-accent/20 p-2">
      {segments.map((segment) => {
        const speaker =
          segment.speakerId === null ? undefined : speakersById.get(segment.speakerId);
        const translation = translationsBySegmentId.get(segment.id);
        const ttsOutput = ttsOutputsBySegmentId.get(segment.id);
        return (
          <li key={segment.id} className="flex flex-col gap-0.5 text-xs">
            <div className="flex items-center gap-2 text-muted-foreground">
              <span className="font-mono">
                {formatDuration(segment.startMs)}–{formatDuration(segment.endMs)}
              </span>
              {speaker !== undefined && (
                <span>
                  {speaker.label}
                  {speaker.estimatedGender !== null
                    ? ` · ${speaker.estimatedGender}`
                    : ""}
                </span>
              )}
              {segment.confidence !== null && (
                <span>{Math.round(segment.confidence * 100)}% confidence</span>
              )}
            </div>
            <p className="text-foreground">{segment.text}</p>
            {translation !== undefined && (
              <p className="italic text-muted-foreground">
                Khmer: {translation.translatedText}
              </p>
            )}
            {ttsOutput !== undefined && (
              <audio
                controls
                className="h-8 w-full max-w-xs"
                src={`data:audio/wav;base64,${ttsOutput.contentBase64}`}
              >
                Your browser does not support the audio element.
              </audio>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** Format a millisecond duration as `h:mm:ss`/`m:ss` for the video list. */
function formatDuration(durationMs: number): string {
  const totalSeconds = Math.max(0, Math.round(durationMs / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const paddedSeconds = seconds.toString().padStart(2, "0");
  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${paddedSeconds}`;
  }
  return `${minutes}:${paddedSeconds}`;
}
