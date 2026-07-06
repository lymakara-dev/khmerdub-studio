import { Plus } from "lucide-react";
import { useState } from "react";

import { CreateProjectDialog } from "@/components/projects/create-project-dialog";
import { DeleteProjectDialog } from "@/components/projects/delete-project-dialog";
import { ProjectListItem } from "@/components/projects/project-list-item";
import { RenameProjectDialog } from "@/components/projects/rename-project-dialog";
import { Button } from "@/components/ui/button";
import { useOpenProject, useProjects } from "@/hooks/use-projects";
import { useAppStore } from "@/store/app-store";
import type { Project } from "@/types/project";

/**
 * Project library page (handbook parts 06/13/21; ADR-0007). Lists every
 * project most-recently-opened first — the recent projects list — and
 * hosts the create, open, rename, and delete workflows. Opening a project
 * stamps its recency on the backend, updates the Electron window title,
 * and records the active project id in the Zustand store.
 */
export function ProjectsPage() {
  const projectsQuery = useProjects();
  const openProject = useOpenProject();
  const activeProjectId = useAppStore((state) => state.activeProjectId);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<Project | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);

  const handleOpen = (project: Project): void => {
    openProject.mutate(project.id);
  };

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
          <p className="text-sm text-muted-foreground">
            Your projects, most recently opened first.
          </p>
        </div>
        <Button onClick={() => setIsCreateOpen(true)}>
          <Plus aria-hidden="true" />
          New project
        </Button>
      </header>

      {openProject.isError && (
        <p className="text-sm text-destructive" role="alert">
          The project could not be opened. {openProject.error.message}
        </p>
      )}

      {projectsQuery.isPending && (
        <div className="flex flex-col gap-2" role="status">
          <p className="text-sm text-muted-foreground">Loading projects…</p>
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
          <div className="h-16 animate-pulse rounded-lg border bg-accent/30" />
        </div>
      )}

      {projectsQuery.isError && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-destructive/50 p-4">
          <p className="text-sm text-destructive" role="alert">
            The project list could not be loaded.{" "}
            {projectsQuery.error.message}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void projectsQuery.refetch()}
          >
            Retry
          </Button>
        </div>
      )}

      {projectsQuery.isSuccess && projectsQuery.data.length === 0 && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed p-8">
          <p className="text-sm font-medium">No projects yet</p>
          <p className="text-sm text-muted-foreground">
            Create a project to start translating and dubbing videos.
          </p>
          <Button onClick={() => setIsCreateOpen(true)}>
            <Plus aria-hidden="true" />
            Create your first project
          </Button>
        </div>
      )}

      {projectsQuery.isSuccess && projectsQuery.data.length > 0 && (
        <ul aria-label="Projects" className="flex flex-col gap-2">
          {projectsQuery.data.map((project) => (
            <ProjectListItem
              key={project.id}
              project={project}
              isActive={project.id === activeProjectId}
              isOpening={openProject.isPending}
              onOpen={handleOpen}
              onRename={setRenameTarget}
              onDelete={setDeleteTarget}
            />
          ))}
        </ul>
      )}

      <CreateProjectDialog open={isCreateOpen} onOpenChange={setIsCreateOpen} />
      <RenameProjectDialog
        project={renameTarget}
        onOpenChange={(open) => {
          if (!open) {
            setRenameTarget(null);
          }
        }}
      />
      <DeleteProjectDialog
        project={deleteTarget}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
      />
    </section>
  );
}
