/**
 * Queue event forwarding tests (part 20, IPC Events; ADR-0008). Covers
 * the allow-list (`isQueueEventName`) and the SSE→renderer forwarder
 * (`createQueueEventForwarder`), including the destroyed-window and
 * no-window guards already established by `../ipc/handlers.test.ts` for
 * window title updates.
 */

import type { BrowserWindow } from "electron";
import { describe, expect, it, vi } from "vitest";

import { createQueueEventForwarder, isQueueEventName } from "./queue-events";

vi.mock("./logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

function fakeWindow(destroyed = false): BrowserWindow {
  return {
    webContents: { send: vi.fn(), isDestroyed: () => destroyed },
  } as unknown as BrowserWindow;
}

describe("isQueueEventName", () => {
  it("accepts the nine part 20 pipeline events (ADR-0008 + ADR-0018's render.completed)", () => {
    for (const name of [
      "queue.updated",
      "job.created",
      "job.started",
      "job.completed",
      "job.failed",
      "stage.started",
      "stage.completed",
      "progress.updated",
      "render.completed",
    ]) {
      expect(isQueueEventName(name)).toBe(true);
    }
  });

  it("rejects unrelated or future event names", () => {
    expect(isQueueEventName("backend.connected")).toBe(false);
    expect(isQueueEventName("backend.disconnected")).toBe(false);
    expect(isQueueEventName("provider.health")).toBe(false);
    expect(isQueueEventName("")).toBe(false);
  });
});

describe("createQueueEventForwarder", () => {
  it("forwards a known event and its raw payload to the main window", () => {
    const window = fakeWindow();
    const forward = createQueueEventForwarder(() => window);

    forward("progress.updated", { jobId: "1", percentage: 42 });

    expect(window.webContents.send).toHaveBeenCalledExactlyOnceWith(
      "progress.updated",
      { jobId: "1", percentage: 42 },
    );
  });

  it("forwards render.completed with its {jobId, videoId} payload (ADR-0018)", () => {
    const window = fakeWindow();
    const forward = createQueueEventForwarder(() => window);

    forward("render.completed", { jobId: "1", videoId: "2" });

    expect(window.webContents.send).toHaveBeenCalledExactlyOnceWith(
      "render.completed",
      { jobId: "1", videoId: "2" },
    );
  });

  it.each([
    "queue.updated",
    "job.created",
    "job.started",
    "job.completed",
    "job.failed",
    "stage.started",
    "stage.completed",
  ])("forwards %s", (name) => {
    const window = fakeWindow();
    const forward = createQueueEventForwarder(() => window);

    forward(name, { jobId: "1" });

    expect(window.webContents.send).toHaveBeenCalledExactlyOnceWith(name, {
      jobId: "1",
    });
  });

  it("drops an unrecognized event without touching webContents", () => {
    const window = fakeWindow();
    const forward = createQueueEventForwarder(() => window);

    forward("provider.health", { any: true });

    expect(window.webContents.send).not.toHaveBeenCalled();
  });

  it("does nothing when there is no main window", () => {
    const forward = createQueueEventForwarder(() => null);
    expect(() => {
      forward("queue.updated", { jobId: "1" });
    }).not.toThrow();
  });

  it("does nothing when the main window's webContents is destroyed", () => {
    const window = fakeWindow(true);
    const forward = createQueueEventForwarder(() => window);

    forward("job.failed", { jobId: "1" });

    expect(window.webContents.send).not.toHaveBeenCalled();
  });

  it("reads the live window on every call rather than a snapshot", () => {
    let current: BrowserWindow | null = null;
    const forward = createQueueEventForwarder(() => current);

    forward("queue.updated", { jobId: "1" });
    const window = fakeWindow();
    current = window;
    forward("queue.updated", { jobId: "2" });

    expect(window.webContents.send).toHaveBeenCalledExactlyOnceWith(
      "queue.updated",
      { jobId: "2" },
    );
  });
});
