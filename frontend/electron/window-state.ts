/**
 * Main window state persistence (handbook part 12, Main Process: window
 * lifecycle; TASKS.md WP-2).
 *
 * Persists the window bounds and maximized flag to a JSON file under the
 * Electron `userData` directory and restores them on launch. A missing or
 * corrupt state file must never affect startup: every read is validated
 * and falls back to the configured defaults. Stored bounds that are fully
 * off-screen (for example after a monitor is unplugged) are discarded.
 */

import * as fs from "node:fs";
import * as path from "node:path";

import { screen, type BrowserWindow, type Rectangle } from "electron";

import type { WindowConfig } from "./config";
import { createLogger } from "./logger";

const logger = createLogger("window-state");

/** Delay between the last resize/move event and the debounced save. */
const SAVE_DEBOUNCE_MS = 500;

/** Persisted shape of the window state file. */
export interface StoredWindowState {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
  readonly maximized: boolean;
}

/** Persists and restores the state of a single window. */
export interface WindowStateStore {
  /** Validated state restored from disk, or null to use defaults. */
  readonly restoredState: StoredWindowState | null;
  /** Attach listeners that persist state on resize/move/close. */
  track(window: BrowserWindow): void;
}

function isFiniteInteger(value: unknown): value is number {
  return typeof value === "number" && Number.isInteger(value);
}

/** Parse the raw state file content; null for any unexpected shape. */
function parseStoredState(raw: string): StoredWindowState | null {
  const parsed: unknown = JSON.parse(raw);
  if (typeof parsed !== "object" || parsed === null) {
    return null;
  }
  const candidate = parsed as Record<string, unknown>;
  const { x, y, width, height, maximized } = candidate;
  if (
    !isFiniteInteger(x) ||
    !isFiniteInteger(y) ||
    !isFiniteInteger(width) ||
    !isFiniteInteger(height) ||
    typeof maximized !== "boolean"
  ) {
    return null;
  }
  return { x, y, width, height, maximized };
}

/** True when the two rectangles share a positive-area intersection. */
function intersects(a: Rectangle, b: Rectangle): boolean {
  const overlapWidth = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
  const overlapHeight = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
  return overlapWidth > 0 && overlapHeight > 0;
}

/**
 * Validate stored state against the window configuration and the current
 * displays. Sizes are clamped to the configured minimums; state whose
 * bounds do not intersect any display work area is rejected so the window
 * never restores fully off-screen. Exported for unit testing.
 */
export function sanitizeStoredState(
  state: StoredWindowState,
  windowConfig: WindowConfig,
  displayWorkAreas: readonly Rectangle[],
): StoredWindowState | null {
  const width = Math.max(state.width, windowConfig.minWidth);
  const height = Math.max(state.height, windowConfig.minHeight);
  const bounds: Rectangle = { x: state.x, y: state.y, width, height };
  const visible = displayWorkAreas.some((area) => intersects(area, bounds));
  if (!visible) {
    return null;
  }
  return { x: bounds.x, y: bounds.y, width, height, maximized: state.maximized };
}

/** Load and validate persisted state; null means "use the defaults". */
function loadStoredState(filePath: string, windowConfig: WindowConfig): StoredWindowState | null {
  let raw: string;
  try {
    raw = fs.readFileSync(filePath, "utf8");
  } catch (readError) {
    const code = (readError as NodeJS.ErrnoException).code;
    if (code !== "ENOENT") {
      logger.warn(`Could not read window state file: ${String(readError)}`);
    }
    return null;
  }

  let stored: StoredWindowState | null;
  try {
    stored = parseStoredState(raw);
  } catch {
    stored = null;
  }
  if (stored === null) {
    logger.warn("Window state file is invalid; using default window bounds");
    return null;
  }

  const workAreas = screen.getAllDisplays().map((display) => display.workArea);
  const sanitized = sanitizeStoredState(stored, windowConfig, workAreas);
  if (sanitized === null) {
    logger.warn("Stored window bounds are off-screen; using default window bounds");
  }
  return sanitized;
}

/** Snapshot the current window state (normal bounds when maximized). */
function captureState(window: BrowserWindow): StoredWindowState {
  const maximized = window.isMaximized();
  const bounds = maximized ? window.getNormalBounds() : window.getBounds();
  return {
    x: bounds.x,
    y: bounds.y,
    width: bounds.width,
    height: bounds.height,
    maximized,
  };
}

/**
 * Create a state store backed by `filePath` (expected:
 * `userData/window-state.json`). Reads and validates the persisted state
 * immediately; call {@link WindowStateStore.track} after the window is
 * created to persist changes. Saves are debounced on resize/move and
 * written synchronously on close so shutdown never loses state.
 */
export function createWindowStateStore(
  filePath: string,
  windowConfig: WindowConfig,
): WindowStateStore {
  const restoredState = loadStoredState(filePath, windowConfig);
  let saveTimer: NodeJS.Timeout | null = null;

  function save(window: BrowserWindow): void {
    if (window.isDestroyed()) {
      return;
    }
    const state = captureState(window);
    try {
      fs.mkdirSync(path.dirname(filePath), { recursive: true });
      fs.writeFileSync(filePath, `${JSON.stringify(state, null, 2)}\n`, "utf8");
    } catch (writeError) {
      logger.warn(`Could not save window state: ${String(writeError)}`);
    }
  }

  return {
    restoredState,
    track(window) {
      const scheduleSave = (): void => {
        if (saveTimer !== null) {
          clearTimeout(saveTimer);
        }
        saveTimer = setTimeout(() => {
          saveTimer = null;
          save(window);
        }, SAVE_DEBOUNCE_MS);
      };
      window.on("resize", scheduleSave);
      window.on("move", scheduleSave);
      window.on("maximize", scheduleSave);
      window.on("unmaximize", scheduleSave);
      // Final synchronous save; the window still reports valid bounds
      // during `close`, before it is destroyed.
      window.on("close", () => {
        if (saveTimer !== null) {
          clearTimeout(saveTimer);
          saveTimer = null;
        }
        save(window);
      });
    },
  };
}
