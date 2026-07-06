/**
 * Dialog service tests (handbook part 12, File Dialogs). Covers picker
 * availability detection, the path/cancel results, and error mapping of
 * structured dialog failures onto ApiError.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  isDirectoryPickerAvailable,
  pickDirectory,
} from "@/services/dialog-service";

import type { KhmerDubApi } from "../../electron/ipc/contract";

function stubIpcApi(overrides: Partial<KhmerDubApi>): Partial<KhmerDubApi> {
  vi.stubGlobal("khmerdub", overrides);
  return overrides;
}

beforeEach(() => {
  vi.spyOn(console, "debug").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("isDirectoryPickerAvailable", () => {
  it("is false outside Electron", () => {
    expect(isDirectoryPickerAvailable()).toBe(false);
  });

  it("is true when the preload API is exposed", () => {
    stubIpcApi({});
    expect(isDirectoryPickerAvailable()).toBe(true);
  });
});

describe("pickDirectory", () => {
  it("returns the chosen path from the export-folder directory picker", async () => {
    const api = stubIpcApi({
      showExportFolderDialog: vi.fn().mockResolvedValue({
        ok: true,
        data: { cancelled: false, path: "/media/demo" },
      }),
    });

    await expect(pickDirectory()).resolves.toBe("/media/demo");
    expect(api.showExportFolderDialog).toHaveBeenCalledOnce();
  });

  it("returns null when the user cancels", async () => {
    stubIpcApi({
      showExportFolderDialog: vi
        .fn()
        .mockResolvedValue({ ok: true, data: { cancelled: true } }),
    });

    await expect(pickDirectory()).resolves.toBeNull();
  });

  it("maps a structured dialog failure onto ApiError", async () => {
    stubIpcApi({
      showExportFolderDialog: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "DIALOG_FAILED",
          message: "The dialog could not be shown.",
          recoverable: true,
        },
      }),
    });

    const outcome = await pickDirectory().then(
      () => undefined,
      (cause: unknown) => cause,
    );

    expect(outcome).toBeInstanceOf(ApiError);
    expect((outcome as ApiError).code).toBe("DIALOG_FAILED");
  });

  it("fails with IPC_CHANNEL_MISSING outside Electron", async () => {
    const outcome = await pickDirectory().then(
      () => undefined,
      (cause: unknown) => cause,
    );

    expect(outcome).toBeInstanceOf(ApiError);
    expect((outcome as ApiError).code).toBe("IPC_CHANNEL_MISSING");
  });
});
