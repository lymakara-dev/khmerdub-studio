/**
 * IPC contract tests (handbook part 12, Testing; part 20, IPC Channels /
 * IPC Events). Guards the shared typed contract itself: naming rules,
 * uniqueness, and the presence of every channel documented by parts 12
 * and 20 plus the accepted extensions recorded in TASKS.md.
 */

import { describe, expect, it } from "vitest";

import { IPC_CHANNELS, IPC_EVENTS } from "./contract";

const channelValues = Object.values(IPC_CHANNELS);
const eventValues = Object.values(IPC_EVENTS);

describe("IPC command channels", () => {
  it("follow the part 12 naming rule: namespace, colon, kebab-case action", () => {
    for (const channel of channelValues) {
      expect(channel).toMatch(/^[a-z]+:[a-z]+(?:-[a-z]+)*$/);
    }
  });

  it("are unique", () => {
    expect(new Set(channelValues).size).toBe(channelValues.length);
  });

  it("include every command channel documented in parts 12 and 20", () => {
    const documented = [
      "project:create",
      "project:open",
      "project:save",
      "project:close",
      "queue:start",
      "queue:pause",
      "queue:resume",
      "queue:cancel",
      "settings:get",
      "settings:update",
      "logs:stream",
      "progress:subscribe",
    ];
    for (const channel of documented) {
      expect(channelValues).toContain(channel);
    }
  });

  it("include the four part 12 native dialog channels", () => {
    expect(IPC_CHANNELS.dialogOpenProject).toBe("dialog:open-project");
    expect(IPC_CHANNELS.dialogSaveProject).toBe("dialog:save-project");
    expect(IPC_CHANNELS.dialogImportVideos).toBe("dialog:import-videos");
    expect(IPC_CHANNELS.dialogSelectExportFolder).toBe(
      "dialog:select-export-folder",
    );
  });

  it("include the accepted backend extension channels", () => {
    expect(IPC_CHANNELS.backendGetStatus).toBe("backend:get-status");
    expect(IPC_CHANNELS.backendGetHealth).toBe("backend:get-health");
    expect(IPC_CHANNELS.backendGetSystem).toBe("backend:get-system");
  });

  it("include the five project data proxy channels (Phase 5 WP-2)", () => {
    expect(IPC_CHANNELS.backendListProjects).toBe("backend:list-projects");
    expect(IPC_CHANNELS.backendCreateProject).toBe("backend:create-project");
    expect(IPC_CHANNELS.backendGetProject).toBe("backend:get-project");
    expect(IPC_CHANNELS.backendUpdateProject).toBe("backend:update-project");
    expect(IPC_CHANNELS.backendDeleteProject).toBe("backend:delete-project");
  });

  it("include the four part 20 project shell commands", () => {
    expect(IPC_CHANNELS.projectCreate).toBe("project:create");
    expect(IPC_CHANNELS.projectOpen).toBe("project:open");
    expect(IPC_CHANNELS.projectSave).toBe("project:save");
    expect(IPC_CHANNELS.projectClose).toBe("project:close");
  });
});

describe("IPC event channels", () => {
  it("use dotted lowercase names per parts 12 and 20", () => {
    for (const event of eventValues) {
      expect(event).toMatch(/^[a-z]+(?:\.[a-z]+)+$/);
    }
  });

  it("are unique and disjoint from command channels", () => {
    expect(new Set(eventValues).size).toBe(eventValues.length);
    for (const event of eventValues) {
      expect(channelValues).not.toContain(event);
    }
  });

  it("include the backend lifecycle events", () => {
    expect(IPC_EVENTS.backendConnected).toBe("backend.connected");
    expect(IPC_EVENTS.backendDisconnected).toBe("backend.disconnected");
  });
});
