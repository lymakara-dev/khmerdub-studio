/**
 * Application store tests (handbook part 06, "State Management").
 * Covers the active-project client state added in Phase 5 (ADR-0007:
 * opening a project loads a database record into application state) and
 * confirms it stays session-only — persistence carries the last-opened
 * page and nothing else.
 */

import { beforeEach, describe, expect, it } from "vitest";

import { DEFAULT_PAGE_PATH, useAppStore } from "@/store/app-store";

beforeEach(() => {
  useAppStore.setState({
    lastOpenedPage: DEFAULT_PAGE_PATH,
    hasRestoredLastOpenedPage: false,
    activeProjectId: null,
  });
});

describe("active project state", () => {
  it("starts with no active project", () => {
    expect(useAppStore.getState().activeProjectId).toBeNull();
  });

  it("records the opened project id", () => {
    useAppStore.getState().setActiveProjectId("proj-1");
    expect(useAppStore.getState().activeProjectId).toBe("proj-1");
  });

  it("clears the active project on close", () => {
    useAppStore.getState().setActiveProjectId("proj-1");
    useAppStore.getState().setActiveProjectId(null);
    expect(useAppStore.getState().activeProjectId).toBeNull();
  });

  it("is not persisted across launches (session-only state)", () => {
    useAppStore.getState().setActiveProjectId("proj-1");
    const partialize = useAppStore.persist.getOptions().partialize;
    expect(partialize).toBeDefined();
    const persisted = partialize?.(useAppStore.getState());
    expect(persisted).toEqual({ lastOpenedPage: DEFAULT_PAGE_PATH });
  });
});
