import { useState } from "react";

import { ExportArtifactResults } from "@/components/export/export-artifact-results";
import { ExportVideoOption } from "@/components/export/export-video-option";
import { Button } from "@/components/ui/button";
import { useExportVideo, useVideos } from "@/hooks/use-videos";
import { ApiError } from "@/services/api-error";
import { pickDirectory } from "@/services/dialog-service";
import { useAppStore } from "@/store/app-store";
import {
  EXPORT_ARTIFACTS,
  SUBTITLE_ARTIFACTS,
  SUBTITLE_MODES,
  subtitleModeLabel,
  type ExportArtifact,
  type ExportArtifactResult,
  type SubtitleMode,
} from "@/types/export";

/**
 * Export page (Phase 18 WP-3; ADR-0018 "ExportPage (replacing the
 * placeholder)"): pick a render-complete video from the active project,
 * choose deliverables from the seven ADR-0018 artifacts, pick a subtitle
 * content mode when `srt`/`vtt` is requested, choose a destination
 * folder via the existing `pickDirectory` (`dialog:select-export-folder`),
 * and export on demand with per-artifact result display (ADR-0009's
 * partial-success posture). No Export Wizard dialog, no re-encode
 * options, no Recent Exports — all three deferred by ADR-0018. Gated on
 * the active project id exactly like `VideosPage`/`TimelinePage`.
 */
export function ExportPage() {
  const activeProjectId = useAppStore((state) => state.activeProjectId);

  if (activeProjectId === null) {
    return (
      <section className="flex flex-col gap-6">
        <PageHeader />
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">Open a project to export its videos</p>
          <p className="text-sm text-muted-foreground">
            Open or create a project from the Projects page first.
          </p>
        </div>
      </section>
    );
  }

  return <ProjectExport projectId={activeProjectId} />;
}

function PageHeader() {
  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">Export</h1>
      <p className="text-sm text-muted-foreground">
        Export a dubbed video&apos;s deliverables into a folder of your choice.
      </p>
    </header>
  );
}

/** Checkbox labels for the seven ADR-0018 artifacts. */
const ARTIFACT_LABELS: Readonly<Record<ExportArtifact, string>> = {
  mp4: "MP4 video (rendered file)",
  mov: "MOV video (remux)",
  mkv: "MKV video (remux)",
  wav: "WAV dub audio",
  mp3: "MP3 dub audio",
  srt: "SRT subtitles",
  vtt: "VTT subtitles",
};

interface ProjectExportProps {
  readonly projectId: string;
}

function ProjectExport({ projectId }: ProjectExportProps) {
  const videosQuery = useVideos(projectId);
  const exportVideo = useExportVideo();

  const [selectedVideoId, setSelectedVideoId] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<ReadonlySet<ExportArtifact>>(
    new Set(),
  );
  const [subtitleMode, setSubtitleMode] = useState<SubtitleMode>("khmer");
  const [destination, setDestination] = useState<string | null>(null);
  const [pickerError, setPickerError] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [results, setResults] = useState<readonly ExportArtifactResult[]>([]);

  // The subtitle-mode picker is only relevant when a subtitle artifact
  // is requested (ADR-0018: the mode picks which mode-named file the
  // srt/vtt artifacts copy).
  const subtitleModeRelevant = [...artifacts].some((artifact) =>
    SUBTITLE_ARTIFACTS.has(artifact),
  );

  const toggleArtifact = (artifact: ExportArtifact, checked: boolean): void => {
    setArtifacts((current) => {
      const next = new Set(current);
      if (checked) {
        next.add(artifact);
      } else {
        next.delete(artifact);
      }
      return next;
    });
  };

  const handleBrowse = async (): Promise<void> => {
    setPickerError(null);
    try {
      const path = await pickDirectory();
      if (path !== null) {
        setDestination(path);
      }
    } catch {
      // The service already logged the structured failure.
      setPickerError("The directory picker could not be opened.");
    }
  };

  const canExport =
    selectedVideoId !== null &&
    artifacts.size > 0 &&
    destination !== null &&
    !exportVideo.isPending;

  const handleExport = (): void => {
    if (selectedVideoId === null || destination === null) {
      return;
    }
    setExportError(null);
    setResults([]);
    exportVideo.mutate(
      {
        videoId: selectedVideoId,
        request: {
          destinationPath: destination,
          // Request order follows the canonical display order.
          artifacts: EXPORT_ARTIFACTS.filter((artifact) =>
            artifacts.has(artifact),
          ),
          subtitleMode,
        },
      },
      {
        onSuccess: (response) => {
          setResults(response.artifacts);
        },
        onError: (error: unknown) => {
          setExportError(
            error instanceof ApiError
              ? error.message
              : "The video could not be exported.",
          );
        },
      },
    );
  };

  return (
    <section className="flex flex-col gap-6">
      <PageHeader />

      {videosQuery.isPending && (
        <p className="text-sm text-muted-foreground" role="status">
          Loading videos…
        </p>
      )}

      {videosQuery.isError && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-destructive/50 p-4">
          <p className="text-sm text-destructive" role="alert">
            The video list could not be loaded. {videosQuery.error.message}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void videosQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      )}

      {videosQuery.isSuccess && videosQuery.data.length === 0 && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">No videos yet</p>
          <p className="text-sm text-muted-foreground">
            Import videos and run the pipeline to completion before exporting.
          </p>
        </div>
      )}

      {videosQuery.isSuccess && videosQuery.data.length > 0 && (
        <>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-medium">Video</legend>
            <ul aria-label="Exportable videos" className="flex flex-col gap-2">
              {videosQuery.data.map((video) => (
                <ExportVideoOption
                  key={video.id}
                  video={video}
                  selected={selectedVideoId === video.id}
                  onSelect={setSelectedVideoId}
                />
              ))}
            </ul>
          </fieldset>

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-medium">Artifacts</legend>
            <ul aria-label="Artifacts" className="flex flex-col gap-1">
              {EXPORT_ARTIFACTS.map((artifact) => (
                <li key={artifact}>
                  <label className="flex w-fit items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={artifacts.has(artifact)}
                      onChange={(event) => {
                        toggleArtifact(artifact, event.target.checked);
                      }}
                      aria-label={ARTIFACT_LABELS[artifact]}
                    />
                    {ARTIFACT_LABELS[artifact]}
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-medium">Subtitle content</legend>
            <div
              className={`flex items-center gap-4 ${
                subtitleModeRelevant ? "" : "opacity-60"
              }`}
            >
              {SUBTITLE_MODES.map((mode) => (
                <label key={mode} className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="subtitle-mode"
                    checked={subtitleMode === mode}
                    disabled={!subtitleModeRelevant}
                    onChange={() => {
                      setSubtitleMode(mode);
                    }}
                    aria-label={subtitleModeLabel(mode)}
                  />
                  {subtitleModeLabel(mode)}
                </label>
              ))}
            </div>
            {!subtitleModeRelevant && (
              <p className="text-xs text-muted-foreground">
                Only used when SRT or VTT subtitles are selected.
              </p>
            )}
          </fieldset>

          <div className="flex flex-col gap-2">
            <p className="text-sm font-medium">Destination folder</p>
            <div className="flex items-center gap-3">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleBrowse()}
              >
                Browse…
              </Button>
              {destination !== null ? (
                <span className="break-all font-mono text-xs text-muted-foreground">
                  {destination}
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">
                  No folder selected.
                </span>
              )}
            </div>
            {pickerError !== null && (
              <p className="text-sm text-destructive" role="alert">
                {pickerError}
              </p>
            )}
          </div>

          <div className="flex flex-col items-start gap-2">
            <Button type="button" disabled={!canExport} onClick={handleExport}>
              {exportVideo.isPending ? "Exporting…" : "Export"}
            </Button>
            {exportError !== null && (
              <p className="text-sm text-destructive" role="alert">
                {exportError}
              </p>
            )}
          </div>

          <ExportArtifactResults results={results} />
        </>
      )}
    </section>
  );
}
