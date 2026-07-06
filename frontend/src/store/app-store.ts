import { create } from "zustand";
import { persist } from "zustand/middleware";

/** Default page shown when no last-opened page has been remembered. */
export const DEFAULT_PAGE_PATH = "/";

/**
 * Application (client) state per Engineering Handbook part 06 ("State
 * Management"). The last-opened page is persisted so the shell can restore
 * it on launch ("Navigation: Remember last opened page"). The active
 * project id (ADR-0007: opening a project loads a database record into
 * application state) is session-only — recency is server state owned by
 * the backend, and the Electron main process keeps its own active-project
 * snapshot for the window title. Server state (the project list itself)
 * belongs to TanStack Query, never in this store.
 */
interface AppState {
  /** Path of the page to restore on the next launch. Persisted. */
  readonly lastOpenedPage: string;
  /** Whether the last-opened page was already restored this session. */
  readonly hasRestoredLastOpenedPage: boolean;
  /** Id of the currently open project, or null when none is open. */
  readonly activeProjectId: string | null;
  readonly setLastOpenedPage: (path: string) => void;
  readonly markLastOpenedPageRestored: () => void;
  readonly setActiveProjectId: (projectId: string | null) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      lastOpenedPage: DEFAULT_PAGE_PATH,
      hasRestoredLastOpenedPage: false,
      activeProjectId: null,
      setLastOpenedPage: (path) => set({ lastOpenedPage: path }),
      markLastOpenedPageRestored: () =>
        set({ hasRestoredLastOpenedPage: true }),
      setActiveProjectId: (projectId) => set({ activeProjectId: projectId }),
    }),
    {
      name: "khmerdub.app-state",
      partialize: (state) => ({ lastOpenedPage: state.lastOpenedPage }),
    },
  ),
);
