/**
 * Reconnecting Server-Sent Events client for the main process (handbook
 * part 12, Backend Client: "Streaming events"; part 20, Streaming: SSE
 * between Electron and FastAPI; ADR-0008: the Electron main process holds
 * the single `GET /api/v1/events` connection).
 *
 * A minimal from-scratch SSE parser over `fetch` and the WHATWG streams
 * API: Node/Electron's main process has no browser `EventSource`, and
 * `fetch`'s streaming response body is already the transport
 * `BackendHttpClient` uses for regular requests (see `./backend-client.ts`).
 *
 * The client never throws out of `start()`/`stop()`: every connection
 * failure — the backend not running yet, a dropped connection, a
 * malformed frame — is logged and followed by a reconnect attempt after
 * `reconnectDelayMs`, until `stop()` is called. This is how ADR-0008's
 * "must reconnect if the connection drops (the backend can restart
 * independently of the shell)" requirement is met: the retry loop does
 * not need to know *why* the previous attempt ended.
 */

import { createLogger } from "./logger";

const logger = createLogger("sse-client");

export interface SseClientConfig {
  /** Absolute URL of the SSE endpoint (e.g. `.../api/v1/events`). */
  readonly url: string;
  /** Delay before retrying after a connection ends or fails. */
  readonly reconnectDelayMs: number;
}

/** Invoked once per named SSE frame with its parsed JSON payload. */
export type SseEventHandler = (eventName: string, payload: unknown) => void;

/**
 * Reconnecting SSE client. `start()` begins connecting in the background
 * and returns immediately; `stop()` aborts any in-flight connection,
 * cancels a pending reconnect timer, and waits for the run loop to settle
 * so no connection or timer is ever left behind (no zombie state on app
 * shutdown). Both methods are idempotent and never throw.
 */
export class SseClient {
  private readonly config: SseClientConfig;
  private readonly onEvent: SseEventHandler;
  private stopped = true;
  private controller: AbortController | null = null;
  private reconnectTimer: NodeJS.Timeout | null = null;
  private reconnectResolve: (() => void) | null = null;
  private runLoop: Promise<void> | null = null;

  constructor(config: SseClientConfig, onEvent: SseEventHandler) {
    this.config = config;
    this.onEvent = onEvent;
  }

  /** Begin connecting. A second call while already running is a no-op. */
  start(): void {
    if (this.runLoop !== null) {
      return;
    }
    this.stopped = false;
    this.runLoop = this.run();
  }

  /**
   * Abort the current connection, cancel any pending reconnect, and wait
   * for the run loop to exit. Never rejects. Safe to call when the
   * client was never started.
   *
   * If the run loop is currently between connections (waiting out
   * `reconnectDelayMs`), clearing the timer alone would leave that wait
   * promise settled by nothing — the loop would block forever. Resolving
   * `reconnectResolve` directly unblocks it so `stop()` always settles.
   */
  async stop(): Promise<void> {
    this.stopped = true;
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.reconnectResolve !== null) {
      const resolve = this.reconnectResolve;
      this.reconnectResolve = null;
      resolve();
    }
    this.controller?.abort();
    const loop = this.runLoop;
    this.runLoop = null;
    if (loop !== null) {
      await loop;
    }
  }

  private async run(): Promise<void> {
    while (!this.stopped) {
      try {
        await this.connectOnce();
      } catch (cause) {
        if (!this.stopped) {
          logger.warn(`SSE connection error: ${toMessage(cause)}`);
        }
      }
      if (this.stopped) {
        return;
      }
      await this.waitBeforeReconnect();
    }
  }

  private waitBeforeReconnect(): Promise<void> {
    return new Promise((resolve) => {
      this.reconnectResolve = resolve;
      this.reconnectTimer = setTimeout(() => {
        this.reconnectTimer = null;
        this.reconnectResolve = null;
        resolve();
      }, this.config.reconnectDelayMs);
      // Never keep the process alive solely to retry a stream connection
      // (mirrors ./logger.ts's flush timer); `stop()` cancels it directly.
      this.reconnectTimer.unref();
    });
  }

  private async connectOnce(): Promise<void> {
    const controller = new AbortController();
    this.controller = controller;
    const response = await fetch(this.config.url, {
      headers: { Accept: "text/event-stream" },
      signal: controller.signal,
    });
    if (!response.ok || response.body === null) {
      throw new Error(`unexpected SSE response status ${String(response.status)}`);
    }
    logger.info(`SSE connected: ${this.config.url}`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) {
          break;
        }
        buffer += decoder.decode(value, { stream: true });
        buffer = this.dispatchFrames(buffer);
      }
    } finally {
      reader.releaseLock();
      logger.info("SSE disconnected");
    }
  }

  /** Split buffered text into complete `\n\n`-terminated SSE frames. */
  private dispatchFrames(buffer: string): string {
    const frames = buffer.split("\n\n");
    const remainder = frames.pop() ?? "";
    for (const frame of frames) {
      this.dispatchFrame(frame);
    }
    return remainder;
  }

  /** Parse one frame's `event:`/`data:` lines and invoke the handler. */
  private dispatchFrame(frame: string): void {
    let eventName: string | null = null;
    const dataLines: string[] = [];
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice("data:".length).trim());
      }
    }
    if (eventName === null || eventName.length === 0 || dataLines.length === 0) {
      return;
    }
    let payload: unknown;
    try {
      payload = JSON.parse(dataLines.join("\n"));
    } catch {
      logger.warn(`Dropped an unparseable SSE frame for event ${eventName}`);
      return;
    }
    this.onEvent(eventName, payload);
  }
}

function toMessage(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}
