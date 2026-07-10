import { Clapperboard } from "lucide-react";

import { useJobRenderJobs } from "@/hooks/use-queue";
import type { Video } from "@/types/video";

/**
 * One selectable video row on the ExportPage (Phase 18 WP-3; ADR-0018).
 * Fetches its own render records with `useJobRenderJobs` rather than
 * threading them down from the page — the same accepted per-row read
 * posture as `components/queue/render-output.tsx` (ADR-0016) and
 * `components/videos/video-list-item.tsx` (ADR-0010).
 *
 * A video is exportable only once it has a completed render (the
 * backend's `EXPORT_NOT_READY` gate). Not-ready videos stay visible but
 * disabled with a hint — mirroring `TimelinePage`'s show-everything
 * posture for not-ready items while keeping the 409 unreachable from
 * normal use.
 */

interface ExportVideoOptionProps {
  readonly video: Video;
  readonly selected: boolean;
  readonly onSelect: (videoId: string) => void;
}

/** Explain why a video cannot be exported yet (part 21, empty states). */
function notReadyHint(
  jobId: string | null,
  renderJobsQuery: ReturnType<typeof useJobRenderJobs>,
): string {
  if (jobId !== null && renderJobsQuery.isPending) {
    return "Checking render status…";
  }
  if (renderJobsQuery.isError) {
    return "The render status could not be loaded.";
  }
  return "No completed render yet — run the pipeline to completion first.";
}

export function ExportVideoOption({
  video,
  selected,
  onSelect,
}: ExportVideoOptionProps) {
  const renderJobsQuery = useJobRenderJobs(video.jobId);
  // The backend's readiness gate is "a completed RenderJob exists";
  // a video with no linked job cannot have one.
  const ready =
    video.jobId !== null &&
    renderJobsQuery.data !== undefined &&
    renderJobsQuery.data.some((renderJob) => renderJob.completed);

  return (
    <li>
      <label
        className={`flex items-center gap-3 rounded-lg border bg-background p-4 ${
          ready ? "cursor-pointer hover:bg-accent/30" : "opacity-60"
        }`}
      >
        <input
          type="radio"
          name="export-video"
          checked={selected}
          disabled={!ready}
          onChange={() => {
            onSelect(video.id);
          }}
          aria-label={`Export ${video.filename}`}
        />
        <Clapperboard
          aria-hidden="true"
          className="size-5 shrink-0 text-muted-foreground"
        />
        <span className="flex flex-col gap-0.5">
          <span className="text-sm font-medium">{video.filename}</span>
          {!ready && (
            <span className="text-xs text-muted-foreground">
              {notReadyHint(video.jobId, renderJobsQuery)}
            </span>
          )}
        </span>
      </label>
    </li>
  );
}
