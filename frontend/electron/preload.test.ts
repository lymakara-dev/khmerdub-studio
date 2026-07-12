/**
 * Preload API contract tests (handbook part 12, Testing: "Preload API
 * tests"; Security: "whitelist exposed APIs").
 *
 * The preload script re-declares the channel string literals (a
 * sandboxed preload cannot require project modules), so these tests pin
 * the runtime behaviour to the shared contract: the exposed surface is
 * exactly `window.khmerdub`, every method invokes its contract channel,
 * and event subscriptions attach/detach on the contract event names.
 */

import type { IpcRendererEvent } from "electron";
import { beforeAll, describe, expect, it, vi } from "vitest";

import {
  IPC_CHANNELS,
  IPC_EVENTS,
  type BackendStatus,
  type KhmerDubApi,
} from "./ipc/contract";

const mocks = vi.hoisted(() => ({
  exposeInMainWorld: vi.fn(),
  invoke: vi.fn(),
  on: vi.fn(),
  removeListener: vi.fn(),
  getPathForFile: vi.fn(),
}));

vi.mock("electron", () => ({
  contextBridge: { exposeInMainWorld: mocks.exposeInMainWorld },
  ipcRenderer: {
    invoke: mocks.invoke,
    on: mocks.on,
    removeListener: mocks.removeListener,
  },
  webUtils: { getPathForFile: mocks.getPathForFile },
}));

let api: KhmerDubApi;

beforeAll(async () => {
  mocks.invoke.mockResolvedValue({ ok: true, data: null });
  await import("./preload");
  const call = mocks.exposeInMainWorld.mock.calls[0];
  if (call === undefined) {
    throw new Error("Preload did not expose an API via the context bridge");
  }
  api = call[1] as KhmerDubApi;
});

describe("exposed surface", () => {
  it("exposes exactly one API, named khmerdub", () => {
    expect(mocks.exposeInMainWorld).toHaveBeenCalledOnce();
    expect(mocks.exposeInMainWorld.mock.calls[0]?.[0]).toBe("khmerdub");
  });

  it("whitelists only the contract methods — no Electron or Node globals", () => {
    expect(Object.keys(api).sort()).toEqual(
      [
        "getBackendStatus",
        "getHealth",
        "getSystem",
        "getSystemMetrics",
        "listProjectRecords",
        "createProjectRecord",
        "getProjectRecord",
        "updateProjectRecord",
        "deleteProjectRecord",
        "getProjectThumbnail",
        "createProject",
        "openProject",
        "saveProject",
        "closeProject",
        "startJob",
        "pauseJob",
        "resumeJob",
        "cancelJob",
        "retryJob",
        "listJobRecords",
        "getJobRecord",
        "getJobLogs",
        "getJobStages",
        "getJobRenderJobs",
        "getQueueStatus",
        "importVideos",
        "importVideoFolder",
        "listVideos",
        "getVideo",
        "deleteVideo",
        "getVideoAssets",
        "exportVideo",
        "listTranscripts",
        "getTranscript",
        "getTranscriptSegments",
        "getTranscriptSpeakers",
        "getTranscriptTranslations",
        "getTranscriptTtsOutputs",
        "updateTranslation",
        "getSettings",
        "updateSettings",
        "listProviders",
        "getProviderHealth",
        "testProvider",
        "resolveDroppedFiles",
        "showOpenProjectDialog",
        "showSaveProjectDialog",
        "showImportVideosDialog",
        "showExportFolderDialog",
        "showImportFolderDialog",
        "onBackendConnected",
        "onBackendDisconnected",
        "onQueueUpdated",
        "onJobCreated",
        "onJobStarted",
        "onJobCompleted",
        "onJobFailed",
        "onStageStarted",
        "onStageCompleted",
        "onProgressUpdated",
        "onRenderCompleted",
      ].sort(),
    );
    for (const value of Object.values(api)) {
      expect(typeof value).toBe("function");
    }
  });
});

describe("request methods invoke their contract channels", () => {
  const PROJECT_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";
  const JOB_ID = "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f";
  const VIDEO_ID = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";
  const TRANSCRIPT_ID = "9c8b7a6f-5e4d-4c3b-8a1f-0e2d3c4b5a6f";
  const TRANSLATION_ID = "9d8c7b6a-5f4e-4d3c-8b2a-1f0e2d3c4b5a";
  const createPayload = {
    name: "Demo Project",
    root_path: "/media/demo",
    description: null,
  };
  const updatePayload = { name: "Renamed", mark_opened: true };
  const savePayload = { description: "Edited" };

  /** [channel, expected invoke arguments after the channel, call]. */
  const cases: readonly (readonly [
    string,
    readonly unknown[],
    () => Promise<unknown>,
  ])[] = [
    [IPC_CHANNELS.backendGetStatus, [], () => api.getBackendStatus()],
    [IPC_CHANNELS.backendGetHealth, [], () => api.getHealth()],
    [IPC_CHANNELS.backendGetSystem, [], () => api.getSystem()],
    [
      IPC_CHANNELS.backendGetSystemMetrics,
      [],
      () => api.getSystemMetrics(),
    ],
    [IPC_CHANNELS.backendListProjects, [], () => api.listProjectRecords()],
    [
      IPC_CHANNELS.backendCreateProject,
      [createPayload],
      () => api.createProjectRecord(createPayload),
    ],
    [
      IPC_CHANNELS.backendGetProject,
      [PROJECT_ID],
      () => api.getProjectRecord(PROJECT_ID),
    ],
    [
      IPC_CHANNELS.backendUpdateProject,
      [PROJECT_ID, updatePayload],
      () => api.updateProjectRecord(PROJECT_ID, updatePayload),
    ],
    [
      IPC_CHANNELS.backendDeleteProject,
      [PROJECT_ID],
      () => api.deleteProjectRecord(PROJECT_ID),
    ],
    [
      IPC_CHANNELS.backendGetProjectThumbnail,
      [PROJECT_ID],
      () => api.getProjectThumbnail(PROJECT_ID),
    ],
    [
      IPC_CHANNELS.transcriptUpdateTranslation,
      [TRANSLATION_ID, { reviewed: true }],
      () => api.updateTranslation(TRANSLATION_ID, { reviewed: true }),
    ],
    [
      IPC_CHANNELS.projectCreate,
      [createPayload],
      () => api.createProject(createPayload),
    ],
    [IPC_CHANNELS.projectOpen, [PROJECT_ID], () => api.openProject(PROJECT_ID)],
    [
      IPC_CHANNELS.projectSave,
      [PROJECT_ID, savePayload],
      () => api.saveProject(PROJECT_ID, savePayload),
    ],
    [IPC_CHANNELS.projectClose, [], () => api.closeProject()],
    [IPC_CHANNELS.queueStart, [JOB_ID], () => api.startJob(JOB_ID)],
    [IPC_CHANNELS.queuePause, [JOB_ID], () => api.pauseJob(JOB_ID)],
    [IPC_CHANNELS.queueResume, [JOB_ID], () => api.resumeJob(JOB_ID)],
    [IPC_CHANNELS.queueCancel, [JOB_ID], () => api.cancelJob(JOB_ID)],
    [IPC_CHANNELS.queueRetry, [JOB_ID], () => api.retryJob(JOB_ID)],
    [IPC_CHANNELS.backendListJobs, [], () => api.listJobRecords()],
    [
      IPC_CHANNELS.backendListJobs,
      ["waiting"],
      () => api.listJobRecords("waiting"),
    ],
    [IPC_CHANNELS.backendGetJob, [JOB_ID], () => api.getJobRecord(JOB_ID)],
    [IPC_CHANNELS.backendGetJobLogs, [JOB_ID], () => api.getJobLogs(JOB_ID)],
    [
      IPC_CHANNELS.backendGetJobStages,
      [JOB_ID],
      () => api.getJobStages(JOB_ID),
    ],
    [
      IPC_CHANNELS.backendGetJobRenderJobs,
      [JOB_ID],
      () => api.getJobRenderJobs(JOB_ID),
    ],
    [IPC_CHANNELS.backendGetQueueStatus, [], () => api.getQueueStatus()],
    [
      IPC_CHANNELS.videoImport,
      [{ project_id: PROJECT_ID, paths: ["/videos/a.mp4"] }],
      () => api.importVideos({ project_id: PROJECT_ID, paths: ["/videos/a.mp4"] }),
    ],
    [
      IPC_CHANNELS.videoImportFolder,
      [{ project_id: PROJECT_ID, directory: "/videos/season-1" }],
      () =>
        api.importVideoFolder({
          project_id: PROJECT_ID,
          directory: "/videos/season-1",
        }),
    ],
    [IPC_CHANNELS.videoList, [PROJECT_ID], () => api.listVideos(PROJECT_ID)],
    [IPC_CHANNELS.videoGet, [VIDEO_ID], () => api.getVideo(VIDEO_ID)],
    [IPC_CHANNELS.videoDelete, [VIDEO_ID], () => api.deleteVideo(VIDEO_ID)],
    [
      IPC_CHANNELS.videoGetAssets,
      [VIDEO_ID],
      () => api.getVideoAssets(VIDEO_ID),
    ],
    [
      IPC_CHANNELS.backendExportVideo,
      [
        VIDEO_ID,
        {
          destination_path: "/exports/out",
          artifacts: ["mp4", "srt"],
          subtitle_mode: "khmer",
        },
      ],
      () =>
        api.exportVideo(VIDEO_ID, {
          destination_path: "/exports/out",
          artifacts: ["mp4", "srt"],
          subtitle_mode: "khmer",
        }),
    ],
    [
      IPC_CHANNELS.transcriptList,
      [VIDEO_ID],
      () => api.listTranscripts(VIDEO_ID),
    ],
    [
      IPC_CHANNELS.transcriptGet,
      [TRANSCRIPT_ID],
      () => api.getTranscript(TRANSCRIPT_ID),
    ],
    [
      IPC_CHANNELS.transcriptGetSegments,
      [TRANSCRIPT_ID],
      () => api.getTranscriptSegments(TRANSCRIPT_ID),
    ],
    [
      IPC_CHANNELS.transcriptGetSpeakers,
      [TRANSCRIPT_ID],
      () => api.getTranscriptSpeakers(TRANSCRIPT_ID),
    ],
    [
      IPC_CHANNELS.transcriptGetTranslations,
      [TRANSCRIPT_ID],
      () => api.getTranscriptTranslations(TRANSCRIPT_ID),
    ],
    [
      IPC_CHANNELS.transcriptGetTtsOutputs,
      [TRANSCRIPT_ID],
      () => api.getTranscriptTtsOutputs(TRANSCRIPT_ID),
    ],
    [IPC_CHANNELS.settingsGet, [], () => api.getSettings()],
    [
      IPC_CHANNELS.settingsUpdate,
      [{ queue_max_retries: 5, ui_theme: null }],
      () => api.updateSettings({ queue_max_retries: 5, ui_theme: null }),
    ],
    [IPC_CHANNELS.backendListProviders, [], () => api.listProviders()],
    [
      IPC_CHANNELS.backendGetProviderHealth,
      [],
      () => api.getProviderHealth(),
    ],
    [
      IPC_CHANNELS.backendTestProvider,
      [{ provider_id: "faster-whisper" }],
      () => api.testProvider({ provider_id: "faster-whisper" }),
    ],
    [IPC_CHANNELS.dialogOpenProject, [], () => api.showOpenProjectDialog()],
    [IPC_CHANNELS.dialogSaveProject, [], () => api.showSaveProjectDialog()],
    [IPC_CHANNELS.dialogImportVideos, [], () => api.showImportVideosDialog()],
    [
      IPC_CHANNELS.dialogSelectExportFolder,
      [],
      () => api.showExportFolderDialog(),
    ],
    [
      IPC_CHANNELS.dialogSelectImportFolder,
      [],
      () => api.showImportFolderDialog(),
    ],
  ];

  it.each(cases)("%s", async (channel, args, callMethod) => {
    mocks.invoke.mockClear();
    const envelope = { ok: true, data: { cancelled: true } };
    mocks.invoke.mockResolvedValue(envelope);

    const result = await callMethod();

    expect(mocks.invoke).toHaveBeenCalledExactlyOnceWith(channel, ...args);
    expect(result).toBe(envelope);
  });
});

describe("event subscriptions", () => {
  const status: BackendStatus = {
    state: "running",
    baseUrl: "http://127.0.0.1:8000",
  };

  const cases: readonly (readonly [
    string,
    (listener: (status: BackendStatus) => void) => () => void,
  ])[] = [
    [IPC_EVENTS.backendConnected, (l) => api.onBackendConnected(l)],
    [IPC_EVENTS.backendDisconnected, (l) => api.onBackendDisconnected(l)],
  ];

  it.each(cases)(
    "%s subscribes, forwards the payload, and unsubscribes",
    (event, subscribeMethod) => {
      mocks.on.mockClear();
      mocks.removeListener.mockClear();
      const listener = vi.fn();

      const unsubscribe = subscribeMethod(listener);

      expect(mocks.on).toHaveBeenCalledOnce();
      const registration = mocks.on.mock.calls[0] as [
        string,
        (event: IpcRendererEvent, status: BackendStatus) => void,
      ];
      expect(registration[0]).toBe(event);

      registration[1]({} as IpcRendererEvent, status);
      expect(listener).toHaveBeenCalledExactlyOnceWith(status);

      unsubscribe();
      expect(mocks.removeListener).toHaveBeenCalledExactlyOnceWith(
        event,
        registration[1],
      );
    },
  );
});

describe("resolveDroppedFiles (Phase 7 WP-3 drag-and-drop)", () => {
  // Fixture stand-ins for renderer File objects; webUtils is mocked, so
  // plain objects are sufficient and no DOM environment is required.
  const fileA = { name: "a.mp4" } as unknown as File;
  const fileB = { name: "b.mkv" } as unknown as File;

  it("resolves each dropped file through webUtils.getPathForFile, preserving order", () => {
    mocks.getPathForFile.mockClear();
    mocks.getPathForFile
      .mockReturnValueOnce("/videos/a.mp4")
      .mockReturnValueOnce("/videos/b.mkv");

    const paths = api.resolveDroppedFiles([fileA, fileB]);

    expect(paths).toEqual(["/videos/a.mp4", "/videos/b.mkv"]);
    expect(mocks.getPathForFile).toHaveBeenCalledTimes(2);
    expect(mocks.getPathForFile).toHaveBeenNthCalledWith(1, fileA);
    expect(mocks.getPathForFile).toHaveBeenNthCalledWith(2, fileB);
  });

  it("maps a File not backed by a disk file (empty path) to null", () => {
    mocks.getPathForFile.mockClear();
    mocks.getPathForFile
      .mockReturnValueOnce("")
      .mockReturnValueOnce("/videos/b.mkv");

    const paths = api.resolveDroppedFiles([fileA, fileB]);

    expect(paths).toEqual([null, "/videos/b.mkv"]);
  });

  it("maps a webUtils exception (non-File input) to null instead of throwing", () => {
    mocks.getPathForFile.mockClear();
    mocks.getPathForFile.mockImplementationOnce(() => {
      throw new TypeError("not a File");
    });
    mocks.getPathForFile.mockReturnValueOnce("/videos/b.mkv");

    const paths = api.resolveDroppedFiles([fileA, fileB]);

    expect(paths).toEqual([null, "/videos/b.mkv"]);
  });

  it("returns an empty array for an empty drop", () => {
    mocks.getPathForFile.mockClear();
    expect(api.resolveDroppedFiles([])).toEqual([]);
    expect(mocks.getPathForFile).not.toHaveBeenCalled();
  });
});

describe("queue event subscriptions (ADR-0008)", () => {
  const payload = { jobId: "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f" };

  const cases: readonly (readonly [
    string,
    (listener: (payload: unknown) => void) => () => void,
  ])[] = [
    [IPC_EVENTS.queueUpdated, (l) => api.onQueueUpdated(l)],
    [IPC_EVENTS.jobCreated, (l) => api.onJobCreated(l)],
    [IPC_EVENTS.jobStarted, (l) => api.onJobStarted(l)],
    [IPC_EVENTS.jobCompleted, (l) => api.onJobCompleted(l)],
    [IPC_EVENTS.jobFailed, (l) => api.onJobFailed(l)],
    [IPC_EVENTS.stageStarted, (l) => api.onStageStarted(l)],
    [IPC_EVENTS.stageCompleted, (l) => api.onStageCompleted(l)],
    [IPC_EVENTS.progressUpdated, (l) => api.onProgressUpdated(l)],
    [IPC_EVENTS.renderCompleted, (l) => api.onRenderCompleted(l)],
  ];

  it.each(cases)(
    "%s subscribes, forwards the raw payload, and unsubscribes",
    (event, subscribeMethod) => {
      mocks.on.mockClear();
      mocks.removeListener.mockClear();
      const listener = vi.fn();

      const unsubscribe = subscribeMethod(listener);

      expect(mocks.on).toHaveBeenCalledOnce();
      const registration = mocks.on.mock.calls[0] as [
        string,
        (event: IpcRendererEvent, payload: unknown) => void,
      ];
      expect(registration[0]).toBe(event);

      registration[1]({} as IpcRendererEvent, payload);
      expect(listener).toHaveBeenCalledExactlyOnceWith(payload);

      unsubscribe();
      expect(mocks.removeListener).toHaveBeenCalledExactlyOnceWith(
        event,
        registration[1],
      );
    },
  );
});
