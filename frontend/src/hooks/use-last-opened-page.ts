import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { PAGE_PATHS } from "@/app/navigation";
import { DEFAULT_PAGE_PATH, useAppStore } from "@/store/app-store";

function isKnownPagePath(path: string): boolean {
  return PAGE_PATHS.includes(path);
}

/**
 * Remember and restore the last opened page (Engineering Handbook part 06,
 * "Navigation"). On the first mount of a session, navigates from the default
 * page to the persisted page; afterwards it records every visited page path
 * in the app store.
 */
export function useLastOpenedPage(): void {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const lastOpenedPage = useAppStore((state) => state.lastOpenedPage);
  const hasRestored = useAppStore((state) => state.hasRestoredLastOpenedPage);
  const setLastOpenedPage = useAppStore((state) => state.setLastOpenedPage);
  const markRestored = useAppStore(
    (state) => state.markLastOpenedPageRestored,
  );

  useEffect(() => {
    if (hasRestored) {
      return;
    }
    markRestored();
    if (
      pathname === DEFAULT_PAGE_PATH &&
      lastOpenedPage !== pathname &&
      isKnownPagePath(lastOpenedPage)
    ) {
      navigate(lastOpenedPage, { replace: true });
    }
  }, [hasRestored, lastOpenedPage, markRestored, navigate, pathname]);

  useEffect(() => {
    if (!hasRestored) {
      return;
    }
    if (isKnownPagePath(pathname)) {
      setLastOpenedPage(pathname);
    }
  }, [hasRestored, pathname, setLastOpenedPage]);
}
