import { useEffect, useState, type FormEvent } from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useRenameProject } from "@/hooks/use-projects";
import type { Project } from "@/types/project";

/**
 * Rename dialog for the project library. Renaming flushes through the
 * `project:save` shell command (ADR-0007: an explicit PATCH flush), so
 * the Electron window title follows when the active project is renamed.
 * Validated with Zod per part 06 ("Forms").
 */

const renameProjectFormSchema = z.object({
  name: z.string().trim().min(1, "Project name is required."),
});

interface RenameProjectDialogProps {
  /** The project being renamed; the dialog is closed when null. */
  readonly project: Project | null;
  readonly onOpenChange: (open: boolean) => void;
}

export function RenameProjectDialog({
  project,
  onOpenChange,
}: RenameProjectDialogProps) {
  const [name, setName] = useState("");
  const [fieldError, setFieldError] = useState<string | null>(null);
  const renameProject = useRenameProject();

  // Prefill the input whenever a new rename target is selected.
  useEffect(() => {
    setName(project?.name ?? "");
    setFieldError(null);
  }, [project]);

  const handleOpenChange = (nextOpen: boolean): void => {
    if (!nextOpen) {
      setFieldError(null);
      renameProject.reset();
    }
    onOpenChange(nextOpen);
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    if (project === null) {
      return;
    }
    const parsed = renameProjectFormSchema.safeParse({ name });
    if (!parsed.success) {
      setFieldError(
        z.flattenError(parsed.error).fieldErrors.name?.[0] ??
          "Project name is required.",
      );
      return;
    }
    setFieldError(null);
    renameProject.mutate(
      { projectId: project.id, name: parsed.data.name },
      {
        onSuccess: () => {
          handleOpenChange(false);
        },
      },
    );
  };

  return (
    <Dialog open={project !== null} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Rename project</DialogTitle>
          <DialogDescription>
            Choose a new name for {project?.name ?? "this project"}.
          </DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-4"
          noValidate
          onSubmit={handleSubmit}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="rename-project-name">Name</Label>
            <Input
              id="rename-project-name"
              value={name}
              autoComplete="off"
              aria-invalid={fieldError !== null}
              onChange={(event) => setName(event.target.value)}
            />
            {fieldError !== null && (
              <p className="text-sm text-destructive" role="alert">
                {fieldError}
              </p>
            )}
          </div>
          {renameProject.isError && (
            <p className="text-sm text-destructive" role="alert">
              {renameProject.error.message} Adjust the name and try again.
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
            <Button type="submit" disabled={renameProject.isPending}>
              {renameProject.isPending ? "Renaming…" : "Rename"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
