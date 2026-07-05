/**
 * Minimal structured logger for the Electron main process.
 *
 * Writes timestamped, scoped lines to stdout/stderr. Never pass secrets,
 * tokens, or API keys to these functions (handbook part 15, Logging
 * Security).
 */

export interface Logger {
  info(message: string, ...details: unknown[]): void;
  warn(message: string, ...details: unknown[]): void;
  error(message: string, ...details: unknown[]): void;
}

function format(scope: string, level: string, message: string): string {
  return `${new Date().toISOString()} [${level}] [${scope}] ${message}`;
}

/** Create a logger bound to a scope such as `backend` or `ipc`. */
export function createLogger(scope: string): Logger {
  return {
    info(message, ...details) {
      console.log(format(scope, "INFO", message), ...details);
    },
    warn(message, ...details) {
      console.warn(format(scope, "WARN", message), ...details);
    },
    error(message, ...details) {
      console.error(format(scope, "ERROR", message), ...details);
    },
  };
}
