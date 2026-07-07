import { Clapperboard, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useJob } from "@/hooks/use-queue";
import { useVideoAssets } from "@/hooks/use-videos";
import { statusLabel } from "@/types/queue";
import type { Video } from "@/types/video";
import { cn } from "@/utils/cn";

/**
 * One row of the video library list (handbook parts 13/21, Video
 * Preview / Video Player metadata; ADR-0010). Purely presentational
 * (part 21: no business logic inside presentation components) except for
 * the two internal reads below — the page owns the delete workflow, but
 * per-video thumbnail/job-status data is fetched independently by each
 * row rather than threaded down as props, matching ADR-0010's accepted
 * per-video request-count cost.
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

  const thumbnail = assetsQuery.data?.find(
    (asset) => asset.assetType === "thumbnail",
  );
  const job = jobQuery.data;

  return (
    <li className="flex items-center gap-4 rounded-lg border bg-background p-4">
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
    </li>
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
