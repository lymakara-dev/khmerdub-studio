/**
 * Active-project state for the main process (TASKS.md Phase 5 WP-2;
 * ADR-0007, Database-Authoritative Projects).
 *
 * The shell tracks at most one active project: `project:open` records the
 * project returned by the backend and `project:close` clears it. The
 * state lives in the main process so future phases (queue, menu items,
 * file associations) can read which project is active without asking the
 * renderer. Nothing is persisted here — recency is the database's
 * `last_opened_at` column, and the store starts empty on every launch.
 *
 * Logging (part 15): operations log project ids and outcomes only.
 * Project names and root paths are user data and are never logged.
 */

import { createLogger } from "./logger";

const logger = createLogger("active-project");

/** Snapshot of the project currently open in the shell. */
export interface ActiveProject {
  readonly id: string;
  readonly name: string;
  readonly rootPath: string;
}

/** Holds the shell's single active project. */
export interface ActiveProjectStore {
  /** The currently active project, or null when none is open. */
  getActive(): ActiveProject | null;
  /** Record `project` as active (the `project:open` success path). */
  setActive(project: ActiveProject): void;
  /** Clear the active project (`project:close`). Idempotent. */
  clear(): void;
}

/**
 * Create the store. The main process owns a single instance (created in
 * `main.ts` and injected into the IPC handlers); the factory shape keeps
 * the state out of module scope and lets tests build isolated stores.
 */
export function createActiveProjectStore(): ActiveProjectStore {
  let active: ActiveProject | null = null;

  return {
    getActive() {
      return active;
    },
    setActive(project) {
      active = project;
      logger.info(`Active project set: ${project.id}`);
    },
    clear() {
      if (active !== null) {
        logger.info(`Active project cleared: ${active.id}`);
      }
      active = null;
    },
  };
}

/**
 * Window title for the current active project: the project name joined
 * to the product name while a project is open, the bare product name
 * otherwise (matching the renderer's `index.html` title).
 */
export function composeWindowTitle(
  appName: string,
  active: ActiveProject | null,
): string {
  return active === null ? appName : `${active.name} — ${appName}`;
}
