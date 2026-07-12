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

  it("includes the backend:get-system-metrics extension channel (ADR-0020 WP-3)", () => {
    expect(IPC_CHANNELS.backendGetSystemMetrics).toBe(
      "backend:get-system-metrics",
    );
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

  it("include the part 20 queue action command channels (WP-3)", () => {
    expect(IPC_CHANNELS.queueStart).toBe("queue:start");
    expect(IPC_CHANNELS.queuePause).toBe("queue:pause");
    expect(IPC_CHANNELS.queueResume).toBe("queue:resume");
    expect(IPC_CHANNELS.queueCancel).toBe("queue:cancel");
  });

  it("includes the accepted queue:retry extension channel (WP-3)", () => {
    // Parts 12/20's queue:* lists predate WP-2's five-action queue
    // surface and name only start/pause/resume/cancel; retry completes
    // the set per the Phase 6 Definition of Done and part 20's REST
    // endpoints (accepted extension, same convention as backend:get-status).
    expect(IPC_CHANNELS.queueRetry).toBe("queue:retry");
  });

  it("include the five job / queue-status data proxy channels (WP-3)", () => {
    expect(IPC_CHANNELS.backendListJobs).toBe("backend:list-jobs");
    expect(IPC_CHANNELS.backendGetJob).toBe("backend:get-job");
    expect(IPC_CHANNELS.backendGetJobLogs).toBe("backend:get-job-logs");
    expect(IPC_CHANNELS.backendGetJobStages).toBe("backend:get-job-stages");
    expect(IPC_CHANNELS.backendGetQueueStatus).toBe("backend:get-queue-status");
  });

  it("include the video import command channels (Phase 7 WP-3)", () => {
    // Parts 12/20 name the /videos endpoints but no video:* channel list;
    // the video:* namespace follows the same accepted-extension
    // convention as queue:retry (TASKS.md Phase 7 WP-3 checklist).
    expect(IPC_CHANNELS.videoImport).toBe("video:import");
    expect(IPC_CHANNELS.videoImportFolder).toBe("video:import-folder");
    expect(IPC_CHANNELS.videoList).toBe("video:list");
    expect(IPC_CHANNELS.videoGet).toBe("video:get");
    expect(IPC_CHANNELS.videoDelete).toBe("video:delete");
  });

  it("includes the video asset delivery channel (Phase 8 WP-3; ADR-0010)", () => {
    expect(IPC_CHANNELS.videoGetAssets).toBe("video:get-assets");
  });

  it("includes the transcript data proxy channels (Phase 9 WP-4; ADR-0011)", () => {
    expect(IPC_CHANNELS.transcriptList).toBe("transcript:list");
    expect(IPC_CHANNELS.transcriptGet).toBe("transcript:get");
    expect(IPC_CHANNELS.transcriptGetSegments).toBe("transcript:get-segments");
  });

  it("includes the speakers data proxy channel (Phase 10 WP-4; ADR-0012)", () => {
    expect(IPC_CHANNELS.transcriptGetSpeakers).toBe("transcript:get-speakers");
  });

  it("includes the translations data proxy channel (Phase 11 WP-4; ADR-0013)", () => {
    expect(IPC_CHANNELS.transcriptGetTranslations).toBe(
      "transcript:get-translations",
    );
  });

  it("includes the project thumbnail data proxy channel (Phase 17 WP-3; ADR-0017)", () => {
    expect(IPC_CHANNELS.backendGetProjectThumbnail).toBe(
      "backend:get-project-thumbnail",
    );
  });

  it("includes the render-jobs data proxy channel (Phase 16 WP-3; ADR-0016)", () => {
    expect(IPC_CHANNELS.backendGetJobRenderJobs).toBe(
      "backend:get-job-render-jobs",
    );
  });

  it("includes the import folder picker dialog channel (Phase 7 WP-3)", () => {
    expect(IPC_CHANNELS.dialogSelectImportFolder).toBe(
      "dialog:select-import-folder",
    );
  });

  it("includes the user export data proxy channel (Phase 18 WP-3; ADR-0018)", () => {
    expect(IPC_CHANNELS.backendExportVideo).toBe("backend:export-video");
  });

  it("includes the settings commands (WP-3; ADR-0019)", () => {
    expect(IPC_CHANNELS.settingsGet).toBe("settings:get");
    expect(IPC_CHANNELS.settingsUpdate).toBe("settings:update");
  });

  it("includes the accepted provider data proxy extension channels (WP-3; ADR-0019)", () => {
    // Parts 12/20 name the /providers REST endpoints but no provider:*
    // channel list; these follow the same accepted-extension convention
    // as the other backend:* data proxies (backend:get-status, the
    // project/job data proxies).
    expect(IPC_CHANNELS.backendListProviders).toBe("backend:list-providers");
    expect(IPC_CHANNELS.backendGetProviderHealth).toBe(
      "backend:get-provider-health",
    );
    expect(IPC_CHANNELS.backendTestProvider).toBe("backend:test-provider");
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

  it("include the eight ADR-0008 read-only queue engine events (WP-3)", () => {
    expect(IPC_EVENTS.queueUpdated).toBe("queue.updated");
    expect(IPC_EVENTS.jobCreated).toBe("job.created");
    expect(IPC_EVENTS.jobStarted).toBe("job.started");
    expect(IPC_EVENTS.jobCompleted).toBe("job.completed");
    expect(IPC_EVENTS.jobFailed).toBe("job.failed");
    expect(IPC_EVENTS.stageStarted).toBe("stage.started");
    expect(IPC_EVENTS.stageCompleted).toBe("stage.completed");
    expect(IPC_EVENTS.progressUpdated).toBe("progress.updated");
  });

  it("includes render.completed as the ninth event (Phase 18; ADR-0018)", () => {
    expect(IPC_EVENTS.renderCompleted).toBe("render.completed");
  });
});
