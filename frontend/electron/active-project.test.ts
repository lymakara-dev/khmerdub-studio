/**
 * Active-project store tests (TASKS.md Phase 5 WP-2; ADR-0007). Covers
 * the state transitions driven by project:open/close, isolation between
 * store instances, and window title composition. Logging discipline
 * (ids only, never names or paths) is asserted against the mocked
 * logger.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  composeWindowTitle,
  createActiveProjectStore,
  type ActiveProject,
} from "./active-project";

const mocks = vi.hoisted(() => ({
  info: vi.fn(),
  warn: vi.fn(),
  error: vi.fn(),
}));

vi.mock("./logger", () => ({
  createLogger: () => ({
    info: mocks.info,
    warn: mocks.warn,
    error: mocks.error,
  }),
}));

const project: ActiveProject = {
  id: "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d",
  name: "Demo Project",
  rootPath: "/media/demo",
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("createActiveProjectStore", () => {
  it("starts with no active project", () => {
    expect(createActiveProjectStore().getActive()).toBeNull();
  });

  it("records and returns the active project", () => {
    const store = createActiveProjectStore();
    store.setActive(project);
    expect(store.getActive()).toEqual(project);
  });

  it("replaces the active project on a subsequent open", () => {
    const store = createActiveProjectStore();
    store.setActive(project);
    const next: ActiveProject = {
      id: "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f",
      name: "Other",
      rootPath: "/media/other",
    };
    store.setActive(next);
    expect(store.getActive()).toEqual(next);
  });

  it("clears the active project and stays cleared on repeat calls", () => {
    const store = createActiveProjectStore();
    store.setActive(project);
    store.clear();
    expect(store.getActive()).toBeNull();
    store.clear();
    expect(store.getActive()).toBeNull();
  });

  it("keeps state isolated between store instances", () => {
    const first = createActiveProjectStore();
    const second = createActiveProjectStore();
    first.setActive(project);
    expect(second.getActive()).toBeNull();
  });

  it("logs project ids only — never names or root paths (part 15)", () => {
    const store = createActiveProjectStore();
    store.setActive(project);
    store.clear();

    const logged = [
      ...mocks.info.mock.calls,
      ...mocks.warn.mock.calls,
      ...mocks.error.mock.calls,
    ]
      .flat()
      .map(String)
      .join("\n");
    expect(logged).toContain(project.id);
    expect(logged).not.toContain(project.name);
    expect(logged).not.toContain(project.rootPath);
  });
});

describe("composeWindowTitle", () => {
  it("returns the bare product name when no project is open", () => {
    expect(composeWindowTitle("KhmerDub Studio", null)).toBe("KhmerDub Studio");
  });

  it("joins the project name to the product name while a project is open", () => {
    expect(composeWindowTitle("KhmerDub Studio", project)).toBe(
      "Demo Project — KhmerDub Studio",
    );
  });
});
