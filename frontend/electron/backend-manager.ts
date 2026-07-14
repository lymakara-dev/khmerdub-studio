/**
 * FastAPI backend lifecycle management (handbook part 12, Backend
 * Startup / Shutdown).
 *
 * Responsibilities:
 * - Spawn the backend process using the configured command.
 * - Poll the health endpoint until the backend is ready.
 * - Report state transitions so the main process can forward
 *   `backend.connected` / `backend.disconnected` events.
 * - Terminate the backend cleanly when the application quits.
 *
 * A failed startup never throws out of {@link BackendManager.start}; it
 * resolves with a `failed` status carrying a structured error.
 */

import { spawn, type ChildProcess } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

import type { BackendConfig } from "./config";
import type { BackendStatus, IpcError } from "./ipc/contract";
import { createLogger } from "./logger";

const logger = createLogger("backend");

export type BackendStatusListener = (status: BackendStatus) => void;

export class BackendManager {
  private readonly config: BackendConfig;
  private readonly listeners = new Set<BackendStatusListener>();
  private child: ChildProcess | null = null;
  private status: BackendStatus;
  private stopping = false;

  constructor(config: BackendConfig) {
    this.config = config;
    this.status = { state: "stopped", baseUrl: config.baseUrl };
  }

  /** Current status snapshot for `backend:get-status`. */
  getStatus(): BackendStatus {
    return this.status;
  }

  /** Subscribe to status transitions. Returns an unsubscribe function. */
  onStatusChange(listener: BackendStatusListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /**
   * Spawn the backend and wait until its health endpoint responds.
   * Resolves with the final status; never rejects.
   */
  async start(): Promise<BackendStatus> {
    if (this.status.state === "starting" || this.status.state === "running") {
      return this.status;
    }
    this.stopping = false;
    this.setStatus({ state: "starting", baseUrl: this.config.baseUrl });
    logger.info(
      `Starting backend: ${this.config.spawn.command} ` +
        `${this.config.spawn.args.join(" ")} (cwd: ${this.config.spawn.cwd})`,
    );

    try {
      this.child = spawn(this.config.spawn.command, this.config.spawn.args, {
        cwd: this.config.spawn.cwd,
        env: { ...process.env, ...this.config.spawn.env },
        stdio: ["ignore", "pipe", "pipe"],
      });
    } catch (spawnError) {
      return this.fail("BACKEND_START_FAILED", "The backend process could not be started.", {
        reason: toMessage(spawnError),
      });
    }

    this.attachProcessHandlers(this.child);
    return this.waitUntilHealthy();
  }

  /**
   * Stop the backend: SIGTERM first, SIGKILL after the configured
   * shutdown timeout (handbook part 12, Shutdown).
   */
  async stop(): Promise<void> {
    const child = this.child;
    this.stopping = true;
    if (child === null || child.exitCode !== null || child.signalCode !== null) {
      this.setStatus({ state: "stopped", baseUrl: this.config.baseUrl });
      return;
    }
    logger.info(`Stopping backend (pid ${String(child.pid ?? "unknown")})`);

    const exited = new Promise<void>((resolve) => {
      child.once("exit", () => {
        resolve();
      });
    });
    child.kill("SIGTERM");
    const result = await Promise.race([
      exited.then(() => "exited" as const),
      delay(this.config.shutdownTimeoutMs).then(() => "timeout" as const),
    ]);
    if (result === "timeout") {
      logger.warn("Backend did not exit after SIGTERM; sending SIGKILL");
      child.kill("SIGKILL");
      await exited;
    }
    this.child = null;
    this.setStatus({ state: "stopped", baseUrl: this.config.baseUrl });
    logger.info("Backend stopped");
  }

  private attachProcessHandlers(child: ChildProcess): void {
    child.stdout?.setEncoding("utf8");
    child.stderr?.setEncoding("utf8");
    child.stdout?.on("data", (chunk: string) => {
      logChildOutput(chunk);
    });
    child.stderr?.on("data", (chunk: string) => {
      logChildOutput(chunk);
    });
    child.on("error", (processError) => {
      // Emitted when the executable cannot be spawned (e.g. uv missing).
      this.fail("BACKEND_START_FAILED", "The backend process could not be started.", {
        reason: toMessage(processError),
      });
    });
    child.on("exit", (code, signal) => {
      if (this.stopping) {
        return;
      }
      logger.error(
        `Backend exited unexpectedly (code: ${String(code)}, signal: ${String(signal)})`,
      );
      this.fail("BACKEND_UNAVAILABLE", "The backend process stopped unexpectedly.", {
        exitCode: code,
        signal,
      });
    });
  }

  /** Poll the health endpoint until ready or the startup timeout lapses. */
  private async waitUntilHealthy(): Promise<BackendStatus> {
    const deadline = Date.now() + this.config.startupTimeoutMs;
    while (Date.now() < deadline) {
      if (this.status.state === "failed") {
        // The process exited or failed to spawn while we were polling.
        return this.status;
      }
      if (await this.isHealthy()) {
        this.setStatus({ state: "running", baseUrl: this.config.baseUrl });
        logger.info(`Backend healthy at ${this.config.healthUrl}`);
        return this.status;
      }
      await delay(this.config.healthPollIntervalMs);
    }
    return this.fail(
      "BACKEND_START_FAILED",
      "The backend did not become healthy before the startup timeout.",
      { healthUrl: this.config.healthUrl, timeoutMs: this.config.startupTimeoutMs },
    );
  }

  /** Single health probe against `/api/v1/health` (envelope per part 20). */
  private async isHealthy(): Promise<boolean> {
    try {
      const response = await fetch(this.config.healthUrl, {
        signal: AbortSignal.timeout(this.config.healthRequestTimeoutMs),
      });
      if (!response.ok) {
        return false;
      }
      const payload: unknown = await response.json();
      return (
        typeof payload === "object" &&
        payload !== null &&
        (payload as { success?: unknown }).success === true
      );
    } catch {
      // Connection refused while the backend is still booting is expected.
      return false;
    }
  }

  private fail(code: string, message: string, details: unknown): BackendStatus {
    const error: IpcError = { code, message, details, recoverable: true };
    logger.error(`${code}: ${message}`, details);
    this.setStatus({ state: "failed", baseUrl: this.config.baseUrl, error });
    return this.status;
  }

  private setStatus(status: BackendStatus): void {
    this.status = status;
    for (const listener of this.listeners) {
      listener(status);
    }
  }
}

/** Forward backend process output to the main process log, line by line. */
function logChildOutput(chunk: string): void {
  for (const line of chunk.split("\n")) {
    const trimmed = line.trimEnd();
    if (trimmed.length > 0) {
      console.log(`[backend-process] ${trimmed}`);
    }
  }
}

function toMessage(value: unknown): string {
  return value instanceof Error ? value.message : String(value);
}
