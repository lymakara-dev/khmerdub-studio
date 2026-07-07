import { useState } from "react";

import { Button } from "@/components/ui/button";
import { DeleteVideoDialog } from "@/components/videos/delete-video-dialog";
import { ImportDropZone } from "@/components/videos/import-drop-zone";
import { ImportSkipList } from "@/components/videos/import-skip-list";
import { VideoListItem } from "@/components/videos/video-list-item";
import { useImportVideoFolder, useImportVideos, useVideos } from "@/hooks/use-videos";
import { ApiError } from "@/services/api-error";
import { useAppStore } from "@/store/app-store";
import type { Video, VideoImportSkip } from "@/types/video";

/**
 * Video library page (handbook parts 06/13/21; ADR-0009). Gated on the
 * renderer's active project id (Zustand `app-store`): videos belong to a
 * project (part 20, `GET /videos?project_id=`), and this is the first
 * page in the app that requires one to be open. There is no per-project
 * workspace shell yet — the Projects page is only the library list — so
 * this is an accepted-extension judgment call (WP-4): render a simple
 * "no active project" empty state instead of crashing or showing a
 * blank page.
 */
export function VideosPage() {
  const activeProjectId = useAppStore((state) => state.activeProjectId);

  if (activeProjectId === null) {
    return (
      <section className="flex flex-col gap-6">
        <PageHeader />
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">
            Open a project to see its videos
          </p>
          <p className="text-sm text-muted-foreground">
            Videos are imported per project. Open or create a project from
            the Projects page first.
          </p>
        </div>
      </section>
    );
  }

  return <ProjectVideoLibrary projectId={activeProjectId} />;
}

function PageHeader() {
  return (
    <header className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold tracking-tight">Videos</h1>
      <p className="text-sm text-muted-foreground">
        Imported videos for the active project.
      </p>
    </header>
  );
}

interface ProjectVideoLibraryProps {
  readonly projectId: string;
}

function ProjectVideoLibrary({ projectId }: ProjectVideoLibraryProps) {
  const videosQuery = useVideos(projectId);
  const importVideos = useImportVideos();
  const importVideoFolder = useImportVideoFolder();
  const [importError, setImportError] = useState<string | null>(null);
  const [lastSkipped, setLastSkipped] = useState<readonly VideoImportSkip[]>(
    [],
  );
  const [deleteTarget, setDeleteTarget] = useState<Video | null>(null);

  const isImporting = importVideos.isPending || importVideoFolder.isPending;

  const handleFilesSelected = (paths: string[]): void => {
    setImportError(null);
    importVideos.mutate(
      { projectId, paths },
      {
        onSuccess: (result) => setLastSkipped(result.skipped),
        onError: (error: unknown) => {
          setImportError(
            error instanceof ApiError
              ? error.message
              : "The videos could not be imported.",
          );
        },
      },
    );
  };

  const handleFolderSelected = (directory: string): void => {
    setImportError(null);
    importVideoFolder.mutate(
      { projectId, directory },
      {
        onSuccess: (result) => setLastSkipped(result.skipped),
        onError: (error: unknown) => {
          setImportError(
            error instanceof ApiError
              ? error.message
              : "The folder could not be imported.",
          );
        },
      },
    );
  };

  return (
    <section className="flex flex-col gap-6">
      <PageHeader />

      <ImportDropZone
        onFilesSelected={handleFilesSelected}
        onFolderSelected={handleFolderSelected}
        disabled={isImporting}
      />

      {importError !== null && (
        <p className="text-sm text-destructive" role="alert">
          {importError}
        </p>
      )}

      <ImportSkipList skipped={lastSkipped} />

      {videosQuery.isPending && (
        <div className="flex flex-col gap-2" role="status">
          <p className="text-sm text-muted-foreground">Loading videos…</p>
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
        </div>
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
            Import video files or a folder to add them to this project.
          </p>
        </div>
      )}

      {videosQuery.isSuccess && videosQuery.data.length > 0 && (
        <ul aria-label="Videos" className="flex flex-col gap-2">
          {videosQuery.data.map((video) => (
            <VideoListItem
              key={video.id}
              video={video}
              onDelete={setDeleteTarget}
            />
          ))}
        </ul>
      )}

      <DeleteVideoDialog
        video={deleteTarget}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
      />
    </section>
  );
}
