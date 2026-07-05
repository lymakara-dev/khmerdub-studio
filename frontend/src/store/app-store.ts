import { create } from "zustand";
import { persist } from "zustand/middleware";

/** Default page shown when no last-opened page has been remembered. */
export const DEFAULT_PAGE_PATH = "/";

/**
 * Application (client) state per Engineering Handbook part 06 ("State
 * Management"). Foundation scope only: the last-opened page is persisted so
 * the shell can restore it on launch ("Navigation: Remember last opened
 * page"). Feature state (active project, queue status, ...) is added by the
 * phases that own those features. Server state belongs to TanStack Query,
 * never in this store.
 */
interface AppState {
  /** Path of the page to restore on the next launch. Persisted. */
  readonly lastOpenedPage: string;
  /** Whether the last-opened page was already restored this session. */
  readonly hasRestoredLastOpenedPage: boolean;
  readonly setLastOpenedPage: (path: string) => void;
  readonly markLastOpenedPageRestored: () => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      lastOpenedPage: DEFAULT_PAGE_PATH,
      hasRestoredLastOpenedPage: false,
      setLastOpenedPage: (path) => set({ lastOpenedPage: path }),
      markLastOpenedPageRestored: () =>
        set({ hasRestoredLastOpenedPage: true }),
    }),
    {
      name: "khmerdub.app-state",
      partialize: (state) => ({ lastOpenedPage: state.lastOpenedPage }),
    },
  ),
);
