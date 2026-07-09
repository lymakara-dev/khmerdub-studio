import { Clapperboard } from "lucide-react";
import { Link } from "react-router-dom";

import { useVideos } from "@/hooks/use-videos";
import { useAppStore } from "@/store/app-store";

/**
 * Timeline / review entry point (handbook parts 06/13/21; Phase 14).
 * Lists the active project's videos; each row links to
 * `/timeline/:videoId` (`TimelineVideoPage`) for that video's waveform
 * and editable segment list. Does not pre-filter to videos that already
 * have translations — `TimelineVideoPage` itself shows a "no transcript
 * yet" empty state, the same posture every read endpoint in this app
 * already takes for a pipeline stage that hasn't run yet, and avoids an
 * extra translations fetch per row just to decide whether to show a
 * link. Gated on the active project id exactly like `VideosPage`.
 */
export function TimelinePage() {
  const activeProjectId = useAppStore((state) => state.activeProjectId);

  if (activeProjectId === null) {
    return (
      <section className="flex flex-col gap-6">
        <PageHeader />
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">Open a project to review its videos</p>
          <p className="text-sm text-muted-foreground">
            Open or create a project from the Projects page first.
          </p>
        </div>
      </section>
    );
  }

  return <ProjectVideoList projectId={activeProjectId} />;
}

function PageHeader() {
  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">Timeline</h1>
      <p className="text-sm text-muted-foreground">
        Pick a video to review and correct its Khmer translation.
      </p>
    </header>
  );
}

interface ProjectVideoListProps {
  readonly projectId: string;
}

function ProjectVideoList({ projectId }: ProjectVideoListProps) {
  const videosQuery = useVideos(projectId);

  return (
    <section className="flex flex-col gap-6">
      <PageHeader />
      {videosQuery.isLoading && (
        <p className="text-sm text-muted-foreground">Loading videos…</p>
      )}
      {videosQuery.isError && (
        <p className="text-sm text-destructive">Failed to load videos.</p>
      )}
      {videosQuery.data !== undefined && videosQuery.data.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No videos in this project yet.
        </p>
      )}
      {videosQuery.data !== undefined && videosQuery.data.length > 0 && (
        <ul className="flex flex-col gap-2">
          {videosQuery.data.map((video) => (
            <li key={video.id}>
              <Link
                to={`/timeline/${video.id}`}
                className="flex items-center gap-3 rounded-lg border bg-background p-4 hover:bg-accent/30"
              >
                <Clapperboard aria-hidden="true" className="size-5 text-muted-foreground" />
                <span className="text-sm font-medium">{video.filename}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
