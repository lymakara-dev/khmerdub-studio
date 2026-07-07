import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useDeleteVideo } from "@/hooks/use-videos";
import type { Video } from "@/types/video";

/**
 * Confirm Delete dialog (handbook part 21, Dialogs; part 13: dialogs for
 * dangerous actions). Deleting removes the video record and its
 * dependent rows; the source media file on disk is not touched.
 */

interface DeleteVideoDialogProps {
  /** The video pending deletion; the dialog is closed when null. */
  readonly video: Video | null;
  readonly onOpenChange: (open: boolean) => void;
}

export function DeleteVideoDialog({ video, onOpenChange }: DeleteVideoDialogProps) {
  const deleteVideo = useDeleteVideo();

  const handleOpenChange = (nextOpen: boolean): void => {
    if (!nextOpen) {
      deleteVideo.reset();
    }
    onOpenChange(nextOpen);
  };

  const handleConfirm = (): void => {
    if (video === null) {
      return;
    }
    deleteVideo.mutate(video.id, {
      onSuccess: () => {
        handleOpenChange(false);
      },
    });
  };

  return (
    <Dialog open={video !== null} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete video</DialogTitle>
          <DialogDescription>
            This removes {video?.filename ?? "this video"} from the project
            library. The source media file on disk is not deleted. This
            cannot be undone.
          </DialogDescription>
        </DialogHeader>
        {deleteVideo.isError && (
          <p className="text-sm text-destructive" role="alert">
            {deleteVideo.error.message} Try again.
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
            disabled={deleteVideo.isPending}
            onClick={handleConfirm}
          >
            {deleteVideo.isPending ? "Deleting…" : "Delete video"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
