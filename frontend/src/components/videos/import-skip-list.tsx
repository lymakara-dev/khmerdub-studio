import { skipCodeLabel, type VideoImportSkip } from "@/types/video";

/**
 * Per-file import feedback (handbook part 21: "per-file import
 * errors/duplicates surfaced to the user"; ADR-0009). Purely
 * presentational; the page supplies the `skipped` array from the most
 * recent `POST /videos/import` response.
 */

interface ImportSkipListProps {
  readonly skipped: readonly VideoImportSkip[];
}

export function ImportSkipList({ skipped }: ImportSkipListProps) {
  if (skipped.length === 0) {
    return null;
  }

  return (
    <div
      role="alert"
      className="flex flex-col gap-2 rounded-lg border border-warning/50 bg-warning/5 p-4"
    >
      <p className="text-sm font-medium">
        {skipped.length} {skipped.length === 1 ? "file was" : "files were"}{" "}
        not imported
      </p>
      <ul className="flex flex-col gap-1">
        {skipped.map((skip) => (
          <li key={skip.path} className="text-xs text-muted-foreground">
            <span className="font-medium text-foreground">{skip.path}</span>
            {" — "}
            {skipCodeLabel(skip.code)}: {skip.message}
          </li>
        ))}
      </ul>
    </div>
  );
}
