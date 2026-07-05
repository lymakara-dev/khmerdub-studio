/**
 * Structured logger for the Electron main process.
 *
 * Writes timestamped, scoped lines to stdout/stderr and mirrors the same
 * lines to a log file under `userData/logs` once {@link initializeFileLogging}
 * has run (handbook part 12, Logging and Shutdown). Lines logged before
 * initialization are buffered, so modules may create and use loggers
 * before Electron resolves the `userData` path.
 *
 * Never pass secrets, tokens, or API keys to these functions (handbook
 * part 15, Logging Security). Log calls never throw: if the file sink
 * fails it is disabled and the failure is reported once to the console.
 */

import * as fs from "node:fs";
import * as path from "node:path";

export interface Logger {
  info(message: string, ...details: unknown[]): void;
  warn(message: string, ...details: unknown[]): void;
  error(message: string, ...details: unknown[]): void;
}

/** Upper bound on buffered lines while the file sink is unavailable. */
const MAX_BUFFERED_LINES = 1_000;
/** Delay between an appended line and the debounced file write. */
const FLUSH_DEBOUNCE_MS = 1_000;

interface FileSinkState {
  /** Absolute log file path; null until initialized. */
  filePath: string | null;
  /** True after an unrecoverable sink failure; sink stays off. */
  disabled: boolean;
  /** Formatted lines waiting to be written. */
  pending: string[];
  /** Lines discarded because the pre-init buffer overflowed. */
  droppedLines: number;
  flushTimer: NodeJS.Timeout | null;
}

const sink: FileSinkState = {
  filePath: null,
  disabled: false,
  pending: [],
  droppedLines: 0,
  flushTimer: null,
};

function format(scope: string, level: string, message: string): string {
  return `${new Date().toISOString()} [${level}] [${scope}] ${message}`;
}

/** Render a detail argument for the log file (console receives it raw). */
function formatDetail(detail: unknown): string {
  if (typeof detail === "string") {
    return detail;
  }
  if (detail instanceof Error) {
    return `${detail.name}: ${detail.message}`;
  }
  try {
    return JSON.stringify(detail) ?? String(detail);
  } catch {
    return String(detail);
  }
}

/** Disable the file sink permanently and report the cause to the console. */
function disableFileSink(cause: unknown): void {
  sink.disabled = true;
  sink.filePath = null;
  sink.pending = [];
  if (sink.flushTimer !== null) {
    clearTimeout(sink.flushTimer);
    sink.flushTimer = null;
  }
  const reason = cause instanceof Error ? cause.message : String(cause);
  console.warn(format("logger", "WARN", `File logging disabled: ${reason}`));
}

/** Buffer a formatted line and schedule a debounced write. Never throws. */
function appendToFile(line: string): void {
  if (sink.disabled) {
    return;
  }
  if (sink.pending.length >= MAX_BUFFERED_LINES) {
    sink.pending.shift();
    sink.droppedLines += 1;
  }
  sink.pending.push(line);
  if (sink.filePath !== null && sink.flushTimer === null) {
    sink.flushTimer = setTimeout(() => {
      sink.flushTimer = null;
      flushLogs();
    }, FLUSH_DEBOUNCE_MS);
    // Never keep the process alive just to flush logs; shutdown calls
    // flushLogs() explicitly (part 12, Shutdown order).
    sink.flushTimer.unref();
  }
}

/**
 * Start mirroring log lines to `main-YYYY-MM-DD.log` inside `directory`
 * (expected: `userData/logs`). Buffered lines are written immediately.
 * Safe to call more than once; only the first call takes effect.
 */
export function initializeFileLogging(directory: string): void {
  if (sink.filePath !== null || sink.disabled) {
    return;
  }
  try {
    fs.mkdirSync(directory, { recursive: true });
    const date = new Date().toISOString().slice(0, 10);
    sink.filePath = path.join(directory, `main-${date}.log`);
    flushLogs();
  } catch (initError) {
    disableFileSink(initError);
  }
}

/**
 * Synchronously write all buffered lines to the log file. Wired into the
 * shutdown path in `main.ts` (handbook part 12, Shutdown: "flush logs").
 * Idempotent and safe to call at any time; never throws.
 */
export function flushLogs(): void {
  if (sink.flushTimer !== null) {
    clearTimeout(sink.flushTimer);
    sink.flushTimer = null;
  }
  if (sink.filePath === null || sink.disabled || sink.pending.length === 0) {
    return;
  }
  const lines = sink.pending;
  sink.pending = [];
  if (sink.droppedLines > 0) {
    lines.unshift(
      format(
        "logger",
        "WARN",
        `Dropped ${String(sink.droppedLines)} log lines buffered before file logging was initialized`,
      ),
    );
    sink.droppedLines = 0;
  }
  try {
    fs.appendFileSync(sink.filePath, `${lines.join("\n")}\n`, "utf8");
  } catch (writeError) {
    disableFileSink(writeError);
  }
}

/** Mirror one line (with rendered details) to the file sink. Never throws. */
function record(line: string, details: readonly unknown[]): void {
  try {
    const suffix = details.length > 0 ? ` ${details.map(formatDetail).join(" ")}` : "";
    appendToFile(line + suffix);
  } catch {
    // Log calls must never throw; the console line was already written.
  }
}

/** Create a logger bound to a scope such as `backend` or `ipc`. */
export function createLogger(scope: string): Logger {
  return {
    info(message, ...details) {
      const line = format(scope, "INFO", message);
      console.log(line, ...details);
      record(line, details);
    },
    warn(message, ...details) {
      const line = format(scope, "WARN", message);
      console.warn(line, ...details);
      record(line, details);
    },
    error(message, ...details) {
      const line = format(scope, "ERROR", message);
      console.error(line, ...details);
      record(line, details);
    },
  };
}
