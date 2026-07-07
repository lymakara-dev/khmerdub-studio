import { FolderInput, Upload } from "lucide-react";
import { useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  isDirectoryPickerAvailable,
  pickImportFolder,
  pickImportVideos,
} from "@/services/dialog-service";
import { getIpcApi } from "@/services/ipc-client";
import { cn } from "@/utils/cn";

/**
 * Import trigger + drag-and-drop zone (handbook parts 13/21, Dialogs /
 * Import Videos; Phase 7 WP-3 IPC surface). Offers the native
 * multi-select dialog, the folder picker, and a drop target that
 * resolves dropped `File` objects to real filesystem paths via
 * `resolveDroppedFiles` — `File.name`/`File.path` are never used as a
 * path (contract doc comment). Native dialogs and file resolution are
 * Electron-only; outside Electron only the (inert) drop target renders.
 */

interface ImportDropZoneProps {
  readonly onFilesSelected: (paths: string[]) => void;
  readonly onFolderSelected: (directory: string) => void;
  readonly disabled?: boolean;
}

export function ImportDropZone({
  onFilesSelected,
  onFolderSelected,
  disabled = false,
}: ImportDropZoneProps) {
  const [isDragActive, setIsDragActive] = useState(false);
  const [pickerError, setPickerError] = useState<string | null>(null);

  const handlePickFiles = async (): Promise<void> => {
    setPickerError(null);
    try {
      const paths = await pickImportVideos();
      if (paths !== null) {
        onFilesSelected(paths);
      }
    } catch {
      // The service already logged the structured failure.
      setPickerError("The import dialog could not be opened.");
    }
  };

  const handlePickFolder = async (): Promise<void> => {
    setPickerError(null);
    try {
      const directory = await pickImportFolder();
      if (directory !== null) {
        onFolderSelected(directory);
      }
    } catch {
      setPickerError("The folder picker could not be opened.");
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>): void => {
    event.preventDefault();
    setIsDragActive(false);
    const api = getIpcApi();
    if (api === undefined) {
      setPickerError("Drag-and-drop import is only available in Electron.");
      return;
    }
    const resolved = api.resolveDroppedFiles([...event.dataTransfer.files]);
    const paths = resolved.filter((path): path is string => path !== null);
    if (paths.length > 0) {
      onFilesSelected(paths);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <div
        role="group"
        aria-label="Import videos"
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragActive(true);
        }}
        onDragLeave={() => setIsDragActive(false)}
        onDrop={handleDrop}
        className={cn(
          "flex flex-col items-center gap-3 rounded-lg border border-dashed p-6 text-center transition-colors",
          isDragActive
            ? "border-primary bg-primary/5"
            : "border-muted-foreground/30",
        )}
      >
        <p className="text-sm text-muted-foreground">
          Drag and drop video files here
        </p>
        {isDirectoryPickerAvailable() && (
          <div className="flex flex-wrap items-center justify-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={disabled}
              onClick={() => void handlePickFiles()}
            >
              <Upload aria-hidden="true" />
              Import files…
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={disabled}
              onClick={() => void handlePickFolder()}
            >
              <FolderInput aria-hidden="true" />
              Import folder…
            </Button>
          </div>
        )}
      </div>
      {pickerError !== null && (
        <p className="text-sm text-destructive" role="alert">
          {pickerError}
        </p>
      )}
    </div>
  );
}
