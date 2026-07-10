import { CircleCheck, CircleX } from "lucide-react";

import type { ExportArtifactResult } from "@/types/export";

/**
 * Per-artifact outcome display for a completed export request (Phase 18
 * WP-3; ADR-0018; ADR-0009's partial-success posture). One row per
 * requested artifact, in request order: success/failure, the output
 * filename, an overwrite note when an existing file was replaced, and
 * the short failure reason on failure.
 */

interface ExportArtifactResultsProps {
  readonly results: readonly ExportArtifactResult[];
}

export function ExportArtifactResults({ results }: ExportArtifactResultsProps) {
  if (results.length === 0) {
    return null;
  }
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-sm font-medium">Export results</h2>
      <ul aria-label="Export results" className="flex flex-col gap-1">
        {results.map((result, index) => (
          // Duplicate artifact names are possible (processed in request
          // order per WP-2), so the index disambiguates the key.
          <li
            key={`${result.artifact}-${String(index)}`}
            className="flex items-start gap-2 rounded-md border p-2 text-sm"
          >
            {result.success ? (
              <CircleCheck
                aria-hidden="true"
                className="mt-0.5 size-4 shrink-0 text-muted-foreground"
              />
            ) : (
              <CircleX
                aria-hidden="true"
                className="mt-0.5 size-4 shrink-0 text-destructive"
              />
            )}
            <span className="flex flex-col gap-0.5">
              <span>
                <span className="font-medium uppercase">{result.artifact}</span>{" "}
                — {result.success ? "exported" : "failed"}
              </span>
              <span className="break-all font-mono text-xs text-muted-foreground">
                {result.filename}
                {result.overwritten && " (replaced an existing file)"}
              </span>
              {!result.success && result.reason !== null && (
                <span className="text-xs text-destructive">{result.reason}</span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
