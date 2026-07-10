import { useJobRenderJobs } from "@/hooks/use-queue";
import type { RenderJob } from "@/types/queue";

/**
 * A completed job's latest render output (Phase 16 WP-3; ADR-0016 "Read
 * API and frontend surface"): encoder, preset, render duration, and the
 * output path as selectable text so the user can find the MP4 on disk.
 * Display only — no reveal-in-folder button, destination choice, or
 * format pickers; that richer export UX belongs to the future
 * export-stage phase. Fetches its own per-job data with `useJobRenderJobs`
 * rather than threading it down from the page, the same accepted per-row
 * read posture as `components/videos/video-list-item.tsx` (ADR-0010).
 */

interface RenderOutputSummaryProps {
  readonly jobId: string;
}

export function RenderOutputSummary({ jobId }: RenderOutputSummaryProps) {
  const renderJobsQuery = useJobRenderJobs(jobId);

  if (renderJobsQuery.isError) {
    return (
      <p className="text-xs text-muted-foreground">
        The render output could not be loaded.
      </p>
    );
  }
  // The list is ordered by creation time; replacement persistence
  // (ADR-0016) means one row per job in practice, but the latest entry is
  // canonical either way. Loading and render-less jobs show nothing —
  // a completed job may predate Phase 16's real rendering stage.
  const latest = renderJobsQuery.data?.at(-1);
  if (latest === undefined) {
    return null;
  }
  return <RenderOutputDetails renderJob={latest} />;
}

interface RenderOutputDetailsProps {
  readonly renderJob: RenderJob;
}

/** Presentational detail line for one render record (part 21). */
function RenderOutputDetails({ renderJob }: RenderOutputDetailsProps) {
  return (
    <div className="flex flex-col gap-0.5 text-xs text-muted-foreground">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-medium text-foreground">Render output</span>
        <span>{renderJob.encoder}</span>
        <span>{renderJob.preset} preset</span>
        {renderJob.renderDurationMs !== null && (
          <span>rendered in {formatRenderDuration(renderJob.renderDurationMs)}</span>
        )}
      </div>
      <span className="select-all break-all font-mono">
        {renderJob.outputPath}
      </span>
    </div>
  );
}

/** Format a millisecond render duration as `12.3s` / `2m 05s`. */
function formatRenderDuration(durationMs: number): string {
  const totalSeconds = Math.max(0, durationMs) / 1000;
  if (totalSeconds < 60) {
    return `${totalSeconds.toFixed(1)}s`;
  }
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = Math.round(totalSeconds % 60);
  return `${minutes}m ${seconds.toString().padStart(2, "0")}s`;
}
