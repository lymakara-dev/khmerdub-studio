import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useDeleteProject } from "@/hooks/use-projects";
import type { Project } from "@/types/project";

/**
 * Confirm Delete dialog (handbook part 21, Dialogs; part 13: dialogs for
 * dangerous actions). Deleting removes the project record and all of its
 * dependent data; the currently open project is closed first so no state
 * points at a missing record. Media files on disk are not touched.
 */

interface DeleteProjectDialogProps {
  /** The project pending deletion; the dialog is closed when null. */
  readonly project: Project | null;
  readonly onOpenChange: (open: boolean) => void;
}

export function DeleteProjectDialog({
  project,
  onOpenChange,
}: DeleteProjectDialogProps) {
  const deleteProject = useDeleteProject();

  const handleOpenChange = (nextOpen: boolean): void => {
    if (!nextOpen) {
      deleteProject.reset();
    }
    onOpenChange(nextOpen);
  };

  const handleConfirm = (): void => {
    if (project === null) {
      return;
    }
    deleteProject.mutate(project.id, {
      onSuccess: () => {
        handleOpenChange(false);
      },
    });
  };

  return (
    <Dialog open={project !== null} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete project</DialogTitle>
          <DialogDescription>
            This permanently deletes {project?.name ?? "this project"} and
            all of its transcripts, translations, and render history. Media
            files in its root directory are not removed. This cannot be
            undone.
          </DialogDescription>
        </DialogHeader>
        {deleteProject.isError && (
          <p className="text-sm text-destructive" role="alert">
            {deleteProject.error.message} Try again.
          </p>
        )}
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => handleOpenChange(false)}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            disabled={deleteProject.isPending}
            onClick={handleConfirm}
          >
            {deleteProject.isPending ? "Deleting…" : "Delete project"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
