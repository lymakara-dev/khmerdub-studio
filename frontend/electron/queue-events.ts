/**
 * Forwards the ADR-0008 read-only queue engine events from the backend's
 * SSE stream to the renderer (handbook part 12, Event Streaming; part 20,
 * IPC Events). Bridges {@link SseClient} onto `BrowserWindow.webContents`.
 *
 * Only the nine events named in part 20 / ADR-0008 / ADR-0018
 * (`queue.updated`, `job.created/started/completed/failed`,
 * `stage.started/completed`, `progress.updated`, `render.completed`)
 * are ever forwarded. An unrecognized event name is logged and dropped
 * rather than forwarded blindly, so a future backend event (e.g.
 * `provider.health`) does not reach the renderer until a work package
 * adds it to the contract.
 */

import type { BrowserWindow } from "electron";

import { IPC_EVENTS } from "./ipc/contract";
import { createLogger } from "./logger";
import type { SseEventHandler } from "./sse-client";

const logger = createLogger("queue-events");

/**
 * The nine part 20 read-only pipeline event names: ADR-0008's eight
 * queue engine events plus ADR-0018's `render.completed` (Phase 18 —
 * emitted when a job's export stage completes successfully).
 */
const QUEUE_EVENT_NAMES: ReadonlySet<string> = new Set<string>([
  IPC_EVENTS.queueUpdated,
  IPC_EVENTS.jobCreated,
  IPC_EVENTS.jobStarted,
  IPC_EVENTS.jobCompleted,
  IPC_EVENTS.jobFailed,
  IPC_EVENTS.stageStarted,
  IPC_EVENTS.stageCompleted,
  IPC_EVENTS.progressUpdated,
  IPC_EVENTS.renderCompleted,
]);

/** True for one of the nine events this bridge forwards. */
export function isQueueEventName(name: string): boolean {
  return QUEUE_EVENT_NAMES.has(name);
}

/**
 * Build the {@link SseEventHandler} passed to `SseClient`: forwards known
 * queue events to the current main window's renderer and drops everything
 * else. `getMainWindow` is a getter (not a snapshot) so the forwarder
 * always targets the live window even if it is recreated.
 *
 * Payloads are forwarded unvalidated — the same transport-only contract
 * as the `backend:*` data proxies (part 20 envelopes): Zod validation
 * stays in the renderer service layer.
 */
export function createQueueEventForwarder(
  getMainWindow: () => BrowserWindow | null,
): SseEventHandler {
  return (name, payload) => {
    if (!isQueueEventName(name)) {
      logger.warn(`Ignoring unrecognized SSE event: ${name}`);
      return;
    }
    const contents = getMainWindow()?.webContents;
    if (contents === undefined || contents.isDestroyed()) {
      return;
    }
    contents.send(name, payload);
  };
}
