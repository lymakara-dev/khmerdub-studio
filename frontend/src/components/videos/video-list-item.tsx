import { Clapperboard, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Video } from "@/types/video";

/**
 * One row of the video library list (handbook parts 13/21, Video
 * Preview / Video Player metadata; part 21: "Placeholder thumbnails" —
 * real thumbnail generation is Phase 8). Purely presentational (part 21:
 * no business logic inside presentation components); the page owns the
 * delete workflow.
 */

interface VideoListItemProps {
  readonly video: Video;
  readonly onDelete: (video: Video) => void;
}

export function VideoListItem({ video, onDelete }: VideoListItemProps) {
  return (
    <li className="flex items-center gap-4 rounded-lg border bg-background p-4">
      <div
        aria-hidden="true"
        className="flex size-16 shrink-0 items-center justify-center rounded-md border bg-accent/30"
      >
        <Clapperboard className="size-6 text-muted-foreground" />
      </div>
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
