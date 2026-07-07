/**
 * Native dialog module tests (handbook part 12, File Dialogs / Security:
 * "sanitize file paths"; part 15, File System Security).
 *
 * `electron.dialog` is mocked (per the Phase 3 plan in TASKS.md — the
 * autonomous session performs no interactive click-through). Covers:
 * - sanitizeDialogPath: empty, null-byte, relative, and traversal
 *   inputs are rejected with DIALOG_PATH_REJECTED; valid paths are
 *   normalized,
 * - cancellation, selection, and failure (DIALOG_FAILED) flows for all
 *   four part 12 dialogs,
 * - single-path narrowing and multi-select sanitization,
 * - dialog parenting to the focused window.
 *
 * All paths in this file are synthetic fixtures; no real user paths.
 */

import type { BrowserWindow, OpenDialogOptions, SaveDialogOptions } from "electron";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  sanitizeDialogPath,
  showExportFolderDialog,
  showImportFolderDialog,
  showImportVideosDialog,
  showOpenProjectDialog,
  showSaveProjectDialog,
} from "./dialogs";

const mocks = vi.hoisted(() => ({
  showOpenDialog: vi.fn(),
  showSaveDialog: vi.fn(),
}));

vi.mock("electron", () => ({
  dialog: {
    showOpenDialog: mocks.showOpenDialog,
    showSaveDialog: mocks.showSaveDialog,
  },
}));

vi.mock("./logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mocks.showOpenDialog.mockResolvedValue({ canceled: true, filePaths: [] });
  mocks.showSaveDialog.mockResolvedValue({ canceled: true, filePath: "" });
});

function pathRejection(reason: "empty" | "null-byte" | "not-absolute") {
  return {
    code: "DIALOG_PATH_REJECTED",
    message: "The selected path failed validation.",
    details: { reason },
    recoverable: true,
  };
}

describe("sanitizeDialogPath", () => {
  it("rejects an empty path", () => {
    expect(sanitizeDialogPath("")).toEqual({
      ok: false,
      error: pathRejection("empty"),
    });
  });

  it("rejects paths containing null bytes", () => {
    expect(sanitizeDialogPath("/videos/clip.mp4\0.txt")).toEqual({
      ok: false,
      error: pathRejection("null-byte"),
    });
  });

  it("rejects relative paths", () => {
    expect(sanitizeDialogPath("videos/clip.mp4")).toEqual({
      ok: false,
      error: pathRejection("not-absolute"),
    });
  });

  it("rejects traversal that escapes to a relative path", () => {
    expect(sanitizeDialogPath("../outside/clip.mp4")).toEqual({
      ok: false,
      error: pathRejection("not-absolute"),
    });
  });

  it("normalizes redundant and traversal segments in absolute paths", () => {
    expect(sanitizeDialogPath("/projects/demo/../khmer//movie.mp4")).toEqual({
      ok: true,
      path: "/projects/khmer/movie.mp4",
    });
  });

  it("accepts a plain absolute path unchanged", () => {
    expect(sanitizeDialogPath("/projects/demo/movie.mp4")).toEqual({
      ok: true,
      path: "/projects/demo/movie.mp4",
    });
  });
});

describe("showOpenProjectDialog", () => {
  it("returns a cancellation marker when the user cancels", async () => {
    const result = await showOpenProjectDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });

  it("returns the sanitized single path on selection", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["/projects/demo/../demo/project.kdp"],
    });

    const result = await showOpenProjectDialog(null);

    expect(result).toEqual({
      ok: true,
      data: { cancelled: false, path: "/projects/demo/project.kdp" },
    });
  });

  it("shows an app-level dialog when no parent window exists", async () => {
    await showOpenProjectDialog(null);
    expect(mocks.showOpenDialog).toHaveBeenCalledOnce();
    const call = mocks.showOpenDialog.mock.calls[0] as [OpenDialogOptions];
    expect(call).toHaveLength(1);
    expect(call[0]).toMatchObject({
      title: "Open Project",
      properties: ["openFile"],
    });
  });

  it("parents the dialog to the focused window when provided", async () => {
    const parent = { id: 7 } as unknown as BrowserWindow;
    await showOpenProjectDialog(parent);
    const call = mocks.showOpenDialog.mock.calls[0] as [
      BrowserWindow,
      OpenDialogOptions,
    ];
    expect(call).toHaveLength(2);
    expect(call[0]).toBe(parent);
  });

  it("rejects a non-absolute dialog result with DIALOG_PATH_REJECTED", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["relative/project.kdp"],
    });

    const result = await showOpenProjectDialog(null);

    expect(result).toEqual({
      ok: false,
      error: pathRejection("not-absolute"),
    });
  });

  it("maps a native dialog failure to DIALOG_FAILED", async () => {
    mocks.showOpenDialog.mockRejectedValue(new Error("display gone"));

    const result = await showOpenProjectDialog(null);

    expect(result).toEqual({
      ok: false,
      error: {
        code: "DIALOG_FAILED",
        message: "The native dialog could not be shown.",
        recoverable: true,
      },
    });
  });

  it("treats an empty confirmed selection as a cancellation", async () => {
    mocks.showOpenDialog.mockResolvedValue({ canceled: false, filePaths: [] });
    const result = await showOpenProjectDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });
});

describe("showSaveProjectDialog", () => {
  it("returns a cancellation marker when the user cancels", async () => {
    const result = await showSaveProjectDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });

  it("treats an empty file path as a cancellation", async () => {
    mocks.showSaveDialog.mockResolvedValue({ canceled: false, filePath: "" });
    const result = await showSaveProjectDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });

  it("returns the sanitized destination path", async () => {
    mocks.showSaveDialog.mockResolvedValue({
      canceled: false,
      filePath: "/projects/output//dub.kdp",
    });

    const result = await showSaveProjectDialog(null);

    expect(result).toEqual({
      ok: true,
      data: { cancelled: false, path: "/projects/output/dub.kdp" },
    });
  });

  it("uses the native save dialog with overwrite confirmation", async () => {
    await showSaveProjectDialog(null);
    const call = mocks.showSaveDialog.mock.calls[0] as [SaveDialogOptions];
    expect(call[0]).toMatchObject({
      title: "Save Project",
      properties: ["createDirectory", "showOverwriteConfirmation"],
    });
  });

  it("rejects a null-byte destination with DIALOG_PATH_REJECTED", async () => {
    mocks.showSaveDialog.mockResolvedValue({
      canceled: false,
      filePath: "/projects/output/dub.kdp\0",
    });

    const result = await showSaveProjectDialog(null);

    expect(result).toEqual({
      ok: false,
      error: pathRejection("null-byte"),
    });
  });
});

describe("showImportVideosDialog", () => {
  it("returns every selected path sanitized", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["/videos/episode-1.mp4", "/videos/extras/../episode-2.mkv"],
    });

    const result = await showImportVideosDialog(null);

    expect(result).toEqual({
      ok: true,
      data: {
        cancelled: false,
        paths: ["/videos/episode-1.mp4", "/videos/episode-2.mkv"],
      },
    });
  });

  it("allows multi-selection of video files", async () => {
    await showImportVideosDialog(null);
    const call = mocks.showOpenDialog.mock.calls[0] as [OpenDialogOptions];
    expect(call[0]).toMatchObject({
      title: "Import Videos",
      properties: ["openFile", "multiSelections"],
    });
    expect(call[0].filters).toEqual([
      { name: "Video Files", extensions: ["mp4", "mov", "mkv", "avi", "webm"] },
    ]);
  });

  it("rejects the whole selection when any path fails sanitization", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["/videos/episode-1.mp4", "not-absolute.mp4"],
    });

    const result = await showImportVideosDialog(null);

    expect(result).toEqual({
      ok: false,
      error: pathRejection("not-absolute"),
    });
  });

  it("returns a cancellation marker when the user cancels", async () => {
    const result = await showImportVideosDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });
});

describe("showImportFolderDialog", () => {
  it("picks a directory and returns the sanitized path", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["/videos/extras/../season-1"],
    });

    const result = await showImportFolderDialog(null);

    expect(result).toEqual({
      ok: true,
      data: { cancelled: false, path: "/videos/season-1" },
    });
    const call = mocks.showOpenDialog.mock.calls[0] as [OpenDialogOptions];
    expect(call[0]).toMatchObject({
      title: "Select Folder to Import",
      properties: ["openDirectory"],
    });
  });

  it("returns a cancellation marker when the user cancels", async () => {
    const result = await showImportFolderDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });

  it("rejects a non-absolute dialog result with DIALOG_PATH_REJECTED", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["relative/folder"],
    });

    const result = await showImportFolderDialog(null);

    expect(result).toEqual({ ok: false, error: pathRejection("not-absolute") });
  });
});

describe("showExportFolderDialog", () => {
  it("picks a directory and returns the sanitized path", async () => {
    mocks.showOpenDialog.mockResolvedValue({
      canceled: false,
      filePaths: ["/exports/khmer-dub/"],
    });

    const result = await showExportFolderDialog(null);

    expect(result).toEqual({
      ok: true,
      data: { cancelled: false, path: "/exports/khmer-dub/" },
    });
    const call = mocks.showOpenDialog.mock.calls[0] as [OpenDialogOptions];
    expect(call[0]).toMatchObject({
      title: "Select Export Folder",
      properties: ["openDirectory", "createDirectory"],
    });
  });

  it("returns a cancellation marker when the user cancels", async () => {
    const result = await showExportFolderDialog(null);
    expect(result).toEqual({ ok: true, data: { cancelled: true } });
  });
});
