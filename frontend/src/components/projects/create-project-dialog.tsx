import { useState, type FormEvent } from "react";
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
import { useCreateProject } from "@/hooks/use-projects";
import {
  isDirectoryPickerAvailable,
  pickDirectory,
} from "@/services/dialog-service";

/**
 * Create Project dialog (handbook part 21, Dialogs). Collects a name, an
 * absolute root directory, and an optional description (part 20, POST
 * /projects). The root directory is chosen through the shell's native
 * directory picker inside Electron; in a plain browser the text input is
 * the only entry path. Validated with Zod per part 06 ("Forms").
 */

const createProjectFormSchema = z.object({
  name: z.string().trim().min(1, "Project name is required."),
  rootPath: z
    .string()
    .trim()
    .min(1, "Root directory is required.")
    .refine(isAbsolutePath, "Root directory must be an absolute path."),
});

/** Matches the backend's absolute-path requirement (POSIX or Windows). */
function isAbsolutePath(path: string): boolean {
  return path.startsWith("/") || /^[A-Za-z]:[\\/]/.test(path);
}

interface FieldErrors {
  readonly name?: string;
  readonly rootPath?: string;
}

interface CreateProjectDialogProps {
  readonly open: boolean;
  readonly onOpenChange: (open: boolean) => void;
}

export function CreateProjectDialog({
  open,
  onOpenChange,
}: CreateProjectDialogProps) {
  const [name, setName] = useState("");
  const [rootPath, setRootPath] = useState("");
  const [description, setDescription] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [pickerError, setPickerError] = useState<string | null>(null);
  const createProject = useCreateProject();

  const handleOpenChange = (nextOpen: boolean): void => {
    if (!nextOpen) {
      setName("");
      setRootPath("");
      setDescription("");
      setFieldErrors({});
      setPickerError(null);
      createProject.reset();
    }
    onOpenChange(nextOpen);
  };

  const handleBrowse = async (): Promise<void> => {
    setPickerError(null);
    try {
      const path = await pickDirectory();
      if (path !== null) {
        setRootPath(path);
        setFieldErrors((errors) => ({ ...errors, rootPath: undefined }));
      }
    } catch {
      // The service already logged the structured failure.
      setPickerError("The directory picker could not be opened.");
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>): void => {
    event.preventDefault();
    const parsed = createProjectFormSchema.safeParse({ name, rootPath });
    if (!parsed.success) {
      const flattened = z.flattenError(parsed.error).fieldErrors;
      setFieldErrors({
        name: flattened.name?.[0],
        rootPath: flattened.rootPath?.[0],
      });
      return;
    }
    setFieldErrors({});
    const trimmedDescription = description.trim();
    createProject.mutate(
      {
        name: parsed.data.name,
        rootPath: parsed.data.rootPath,
        ...(trimmedDescription !== ""
          ? { description: trimmedDescription }
          : {}),
      },
      {
        onSuccess: () => {
          handleOpenChange(false);
        },
      },
    );
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create project</DialogTitle>
          <DialogDescription>
            A project is a name plus the directory that holds its media
            files.
          </DialogDescription>
        </DialogHeader>
        <form
          className="flex flex-col gap-4"
          noValidate
          onSubmit={handleSubmit}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="create-project-name">Name</Label>
            <Input
              id="create-project-name"
              value={name}
              autoComplete="off"
              aria-invalid={fieldErrors.name !== undefined}
              onChange={(event) => setName(event.target.value)}
            />
            {fieldErrors.name !== undefined && (
              <p className="text-sm text-destructive" role="alert">
                {fieldErrors.name}
              </p>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="create-project-root">Root directory</Label>
            <div className="flex gap-2">
              <Input
                id="create-project-root"
                value={rootPath}
                autoComplete="off"
                placeholder="/path/to/project"
                aria-invalid={fieldErrors.rootPath !== undefined}
                onChange={(event) => setRootPath(event.target.value)}
              />
              {isDirectoryPickerAvailable() && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void handleBrowse()}
                >
                  Browse…
                </Button>
              )}
            </div>
            {fieldErrors.rootPath !== undefined && (
              <p className="text-sm text-destructive" role="alert">
                {fieldErrors.rootPath}
              </p>
            )}
            {pickerError !== null && (
              <p className="text-sm text-destructive" role="alert">
                {pickerError}
              </p>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="create-project-description">
              Description (optional)
            </Label>
            <Input
              id="create-project-description"
              value={description}
              autoComplete="off"
              onChange={(event) => setDescription(event.target.value)}
            />
          </div>
          {createProject.isError && (
            <p className="text-sm text-destructive" role="alert">
              {createProject.error.message} Adjust the details and try again.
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
            <Button type="submit" disabled={createProject.isPending}>
              {createProject.isPending ? "Creating…" : "Create project"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
