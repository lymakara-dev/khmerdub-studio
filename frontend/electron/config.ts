/**
 * Single source of configuration for the Electron main process.
 *
 * Every port, host, path, and timeout used by the shell lives here.
 * Values may be overridden through environment variables shared with the
 * backend (`KHMERDUB_HOST`, `KHMERDUB_PORT`) so both processes always
 * agree on the backend address. No other module may hardcode these
 * values (AGENTS.md: no hardcoded configuration).
 */

import * as path from "node:path";

/** Product name shown in native menus and dialogs. */
const APP_DISPLAY_NAME = "KhmerDub Studio";

/** Backend address defaults; mirror `backend/app/config/settings.py`. */
const DEFAULT_BACKEND_HOST = "127.0.0.1";
const DEFAULT_BACKEND_PORT = 8000;

/** Vite dev server default; mirror `npm run dev` output. */
const DEFAULT_DEV_SERVER_URL = "http://localhost:5173";

/** Health check timeout per handbook part 20 (Timeouts). */
const HEALTH_REQUEST_TIMEOUT_MS = 5_000;
/** General API timeout per handbook part 20 (Timeouts, API: 30s). */
const API_REQUEST_TIMEOUT_MS = 30_000;
const HEALTH_POLL_INTERVAL_MS = 500;
const BACKEND_STARTUP_TIMEOUT_MS = 30_000;
const BACKEND_SHUTDOWN_TIMEOUT_MS = 5_000;
/**
 * Delay before retrying the ADR-0008 `GET /api/v1/events` SSE stream
 * after it ends or fails (WP-3, Event Streaming). Part 20 gives the
 * stream itself an unlimited timeout while active; this bounds only how
 * quickly the main process notices and recovers from a drop.
 */
const SSE_RECONNECT_DELAY_MS = 2_000;

const WINDOW_DEFAULT_WIDTH = 1280;
const WINDOW_DEFAULT_HEIGHT = 800;
const WINDOW_MIN_WIDTH = 1024;
const WINDOW_MIN_HEIGHT = 640;

export interface BackendSpawnConfig {
  readonly command: string;
  readonly args: readonly string[];
  readonly cwd: string;
  /** Extra environment variables merged over `process.env` when spawning. */
  readonly env?: Readonly<Record<string, string>>;
}

export interface BackendConfig {
  readonly host: string;
  readonly port: number;
  readonly baseUrl: string;
  readonly healthUrl: string;
  /** ADR-0008 SSE endpoint: `GET /api/v1/events`. */
  readonly eventsUrl: string;
  readonly spawn: BackendSpawnConfig;
  readonly healthRequestTimeoutMs: number;
  readonly apiRequestTimeoutMs: number;
  readonly healthPollIntervalMs: number;
  readonly startupTimeoutMs: number;
  readonly shutdownTimeoutMs: number;
  readonly sseReconnectDelayMs: number;
}

export interface WindowConfig {
  readonly width: number;
  readonly height: number;
  readonly minWidth: number;
  readonly minHeight: number;
}

export interface ShellConfig {
  /** Product name shown in native menus and dialogs. */
  readonly appName: string;
  readonly isDev: boolean;
  readonly repoRoot: string;
  /** Absolute path to the compiled preload script. */
  readonly preloadPath: string;
  /** Vite dev server URL loaded in development. */
  readonly devServerUrl: string;
  /** Absolute path to the production renderer entry point. */
  readonly rendererIndexPath: string;
  readonly backend: BackendConfig;
  readonly window: WindowConfig;
}

/** Parse and validate an optional TCP port from the environment. */
function resolveBackendPort(rawValue: string | undefined): number {
  if (rawValue === undefined || rawValue === "") {
    return DEFAULT_BACKEND_PORT;
  }
  const port = Number.parseInt(rawValue, 10);
  if (!Number.isInteger(port) || port < 1 || port > 65_535) {
    throw new Error(
      `Invalid KHMERDUB_PORT value "${rawValue}": expected an integer between 1 and 65535.`,
    );
  }
  return port;
}

/**
 * Build the shell configuration.
 *
 * @param isPackaged Pass `app.isPackaged`; injected so this module stays
 * testable without Electron.
 * @param userDataDir Pass `app.getPath("userData")` in packaged mode
 * (an AppImage mount is read-only, so the backend's data directory
 * cannot stay the dev-tree-relative default). Unused in dev mode.
 * @param resourcesPath Pass `process.resourcesPath` in packaged mode
 * (locates the bundled Python runtime). Unused in dev mode. Threaded
 * in explicitly, like `isPackaged`/`userDataDir`, so this function
 * stays callable under plain Node (Vitest) without any Electron
 * globals present.
 */
export function createShellConfig(
  isPackaged: boolean,
  userDataDir?: string,
  resourcesPath?: string,
): ShellConfig {
  // Compiled output lives in frontend/electron/dist/, so the repository
  // root is three levels up.
  const repoRoot = path.resolve(__dirname, "..", "..", "..");

  const host = process.env["KHMERDUB_HOST"] ?? DEFAULT_BACKEND_HOST;
  const port = resolveBackendPort(process.env["KHMERDUB_PORT"]);
  const baseUrl = `http://${host}:${String(port)}`;

  const spawn: BackendSpawnConfig = isPackaged
    ? {
        command: path.join(resourcesPath ?? "", "python-runtime", "bin", "python3.13"),
        args: [
          "-m",
          "uvicorn",
          "backend.app.main:app",
          "--host",
          host,
          "--port",
          String(port),
        ],
        cwd: resourcesPath ?? repoRoot,
        env:
          userDataDir === undefined
            ? undefined
            : {
                // pydantic-settings maps env_prefix "KHMERDUB_" + the
                // exact field name, uppercased, with no abbreviation --
                // verified directly (KHMERDUB_DATA_DIR does NOT work).
                KHMERDUB_DATA_DIRECTORY: userDataDir,
                // The backend's log_directory default ("logs/application")
                // is relative like data_directory, and hits the same
                // read-only AppImage mount problem (Settings.data_directory
                // above) if left unset in packaged mode.
                KHMERDUB_LOG_DIRECTORY: path.join(userDataDir, "logs", "application"),
              },
      }
    : {
        command: "uv",
        args: [
          "run",
          "--extra",
          "dev",
          "python",
          "-m",
          "uvicorn",
          "backend.app.main:app",
          "--host",
          host,
          "--port",
          String(port),
        ],
        cwd: repoRoot,
      };

  return {
    appName: APP_DISPLAY_NAME,
    isDev: !isPackaged,
    repoRoot,
    preloadPath: path.join(__dirname, "preload.js"),
    devServerUrl: process.env["VITE_DEV_SERVER_URL"] ?? DEFAULT_DEV_SERVER_URL,
    rendererIndexPath: path.resolve(__dirname, "..", "..", "dist", "index.html"),
    backend: {
      host,
      port,
      baseUrl,
      healthUrl: `${baseUrl}/api/v1/health`,
      eventsUrl: `${baseUrl}/api/v1/events`,
      spawn,
      healthRequestTimeoutMs: HEALTH_REQUEST_TIMEOUT_MS,
      apiRequestTimeoutMs: API_REQUEST_TIMEOUT_MS,
      healthPollIntervalMs: HEALTH_POLL_INTERVAL_MS,
      startupTimeoutMs: BACKEND_STARTUP_TIMEOUT_MS,
      shutdownTimeoutMs: BACKEND_SHUTDOWN_TIMEOUT_MS,
      sseReconnectDelayMs: SSE_RECONNECT_DELAY_MS,
    },
    window: {
      width: WINDOW_DEFAULT_WIDTH,
      height: WINDOW_DEFAULT_HEIGHT,
      minWidth: WINDOW_MIN_WIDTH,
      minHeight: WINDOW_MIN_HEIGHT,
    },
  };
}
