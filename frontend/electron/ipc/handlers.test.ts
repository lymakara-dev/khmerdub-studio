/**
 * Main-process IPC handler tests (handbook part 12, Testing: "Main
 * process tests"; Security: "validate IPC sender").
 *
 * Covers, for every registered channel:
 * - registration under the shared contract name,
 * - sender validation (non-main frames and untrusted origins are
 *   rejected with IPC_SENDER_REJECTED before any work happens),
 * - payload rejection (IPC_INVALID_PAYLOAD) on the zero-argument
 *   channels and on malformed project ids/payloads,
 * - the part 20 timeouts forwarded to the backend client
 *   (health 5s, API 30s),
 * - the ADR-0007 project shell commands: active-project state
 *   transitions and window title updates on success only.
 *
 * The `electron` module and the collaborators owned by other suites
 * (backend-client, dialogs) are mocked; sender-validation logic runs
 * for real via window-manager's allow-list, and the active-project
 * store is the real module.
 */

import type { IpcMainInvokeEvent } from "electron";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createActiveProjectStore,
  type ActiveProjectStore,
} from "../active-project";
import type { BackendManager } from "../backend-manager";
import type { ShellConfig } from "../config";
import {
  IPC_CHANNELS,
  type BackendHttpResponse,
  type BackendStatus,
  type IpcResult,
} from "./contract";
import { registerIpcHandlers, unregisterIpcHandlers } from "./handlers";

const mocks = vi.hoisted(() => ({
  ipcHandle: vi.fn(),
  ipcRemoveHandler: vi.fn(),
  getFocusedWindow: vi.fn((): unknown => null),
  getAllWindows: vi.fn((): unknown[] => []),
  clientGet: vi.fn(),
  clientPost: vi.fn(),
  clientPatch: vi.fn(),
  clientDelete: vi.fn(),
  showOpenProjectDialog: vi.fn(),
  showSaveProjectDialog: vi.fn(),
  showImportVideosDialog: vi.fn(),
  showExportFolderDialog: vi.fn(),
  showImportFolderDialog: vi.fn(),
  collectVideoFiles: vi.fn(),
}));

vi.mock("electron", () => ({
  app: {},
  shell: {},
  dialog: {},
  ipcMain: { handle: mocks.ipcHandle, removeHandler: mocks.ipcRemoveHandler },
  BrowserWindow: {
    getFocusedWindow: mocks.getFocusedWindow,
    getAllWindows: mocks.getAllWindows,
  },
}));

vi.mock("../backend-client", () => ({
  BackendHttpClient: class {
    get = mocks.clientGet;
    post = mocks.clientPost;
    patch = mocks.clientPatch;
    delete = mocks.clientDelete;
  },
}));

vi.mock("../dialogs", () => ({
  showOpenProjectDialog: mocks.showOpenProjectDialog,
  showSaveProjectDialog: mocks.showSaveProjectDialog,
  showImportVideosDialog: mocks.showImportVideosDialog,
  showExportFolderDialog: mocks.showExportFolderDialog,
  showImportFolderDialog: mocks.showImportFolderDialog,
}));

vi.mock("../video-import", () => ({
  collectVideoFiles: mocks.collectVideoFiles,
}));

vi.mock("../logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

const DEV_SERVER_URL = "http://localhost:5173";
const RENDERER_INDEX_PATH = "/opt/khmerdub/frontend/dist/index.html";

/** Part 20 timeout values (Timeouts: health 5s, API 30s). */
const HEALTH_TIMEOUT_MS = 5_000;
const API_TIMEOUT_MS = 30_000;

function createConfig(overrides: Partial<ShellConfig> = {}): ShellConfig {
  return {
    appName: "KhmerDub Studio",
    isDev: true,
    repoRoot: "/opt/khmerdub",
    preloadPath: "/opt/khmerdub/frontend/electron/dist/preload.js",
    devServerUrl: DEV_SERVER_URL,
    rendererIndexPath: RENDERER_INDEX_PATH,
    backend: {
      host: "127.0.0.1",
      port: 8000,
      baseUrl: "http://127.0.0.1:8000",
      healthUrl: "http://127.0.0.1:8000/api/v1/health",
      eventsUrl: "http://127.0.0.1:8000/api/v1/events",
      spawn: { command: "uv", args: [], cwd: "/opt/khmerdub" },
      healthRequestTimeoutMs: HEALTH_TIMEOUT_MS,
      apiRequestTimeoutMs: API_TIMEOUT_MS,
      healthPollIntervalMs: 500,
      startupTimeoutMs: 30_000,
      shutdownTimeoutMs: 5_000,
      sseReconnectDelayMs: 2_000,
    },
    window: { width: 1280, height: 800, minWidth: 1024, minHeight: 640 },
    ...overrides,
  };
}

const backendStatus: BackendStatus = {
  state: "running",
  baseUrl: "http://127.0.0.1:8000",
};

const backendManager = {
  getStatus: () => backendStatus,
} as unknown as BackendManager;

/** Register the handlers with a fresh active-project store. */
function register(config: ShellConfig = createConfig()): ActiveProjectStore {
  const store = createActiveProjectStore();
  registerIpcHandlers(config, backendManager, store);
  return store;
}

const PROJECT_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";
const TRANSLATION_ID = "22222222-2222-2222-2222-222222222222";
const proxiedTranslation: IpcResult<BackendHttpResponse> = {
  ok: true,
  data: {
    status: 200,
    payload: { success: true, data: { id: TRANSLATION_ID } },
  },
};
const OTHER_PROJECT_ID = "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f";

/** Part 20 project record as returned by the backend (WP-1 shape). */
const projectRecord = {
  id: PROJECT_ID,
  name: "Demo Project",
  root_path: "/media/demo",
  description: null,
  thumbnail_path: null,
  last_opened_at: "2026-07-06T00:00:00Z",
  created_at: "2026-07-06T00:00:00Z",
  updated_at: "2026-07-06T00:00:00Z",
};

const projectEnvelope = { success: true, data: projectRecord, meta: {} };

const proxiedProject = {
  ok: true,
  data: { status: 200, requestId: "req-1", payload: projectEnvelope },
};

const createPayload = {
  name: "Demo Project",
  root_path: "/media/demo",
  description: "A demo",
};

/** Window stub capturing title updates. */
function fakeWindow(): { isDestroyed: () => boolean; setTitle: ReturnType<typeof vi.fn> } {
  return { isDestroyed: () => false, setTitle: vi.fn() };
}

/** Event whose sender frame is the main frame at a trusted URL. */
function trustedEvent(url = `${DEV_SERVER_URL}/`): IpcMainInvokeEvent {
  const mainFrame = { url };
  return {
    senderFrame: mainFrame,
    sender: { mainFrame },
  } as unknown as IpcMainInvokeEvent;
}

/** Event from a sub-frame (senderFrame !== sender.mainFrame). */
function subFrameEvent(url = `${DEV_SERVER_URL}/`): IpcMainInvokeEvent {
  return {
    senderFrame: { url },
    sender: { mainFrame: { url } },
  } as unknown as IpcMainInvokeEvent;
}

/** Event from a main frame at an origin outside the allow-list. */
function untrustedOriginEvent(): IpcMainInvokeEvent {
  return trustedEvent("https://attacker.example/");
}

type Handler = (
  event: IpcMainInvokeEvent,
  ...args: unknown[]
) => Promise<IpcResult<unknown>> | IpcResult<unknown>;

function registeredHandler(channel: string): Handler {
  const call = mocks.ipcHandle.mock.calls.find(
    (candidate): candidate is [string, Handler] => candidate[0] === channel,
  );
  if (call === undefined) {
    throw new Error(`No handler registered for channel ${channel}`);
  }
  return call[1];
}

async function invoke(
  channel: string,
  event: IpcMainInvokeEvent,
  ...args: unknown[]
): Promise<IpcResult<unknown>> {
  return registeredHandler(channel)(event, ...args);
}

const IMPLEMENTED_CHANNELS = [
  IPC_CHANNELS.backendGetStatus,
  IPC_CHANNELS.backendGetHealth,
  IPC_CHANNELS.backendGetSystem,
  IPC_CHANNELS.backendGetSystemMetrics,
  IPC_CHANNELS.backendListProjects,
  IPC_CHANNELS.backendCreateProject,
  IPC_CHANNELS.backendGetProject,
  IPC_CHANNELS.backendUpdateProject,
  IPC_CHANNELS.backendDeleteProject,
  IPC_CHANNELS.backendGetProjectThumbnail,
  IPC_CHANNELS.projectCreate,
  IPC_CHANNELS.projectOpen,
  IPC_CHANNELS.projectSave,
  IPC_CHANNELS.projectClose,
  IPC_CHANNELS.queueStart,
  IPC_CHANNELS.queuePause,
  IPC_CHANNELS.queueResume,
  IPC_CHANNELS.queueCancel,
  IPC_CHANNELS.queueRetry,
  IPC_CHANNELS.backendListJobs,
  IPC_CHANNELS.backendGetJob,
  IPC_CHANNELS.backendGetJobLogs,
  IPC_CHANNELS.backendGetJobStages,
  IPC_CHANNELS.backendGetJobRenderJobs,
  IPC_CHANNELS.backendGetQueueStatus,
  IPC_CHANNELS.videoImport,
  IPC_CHANNELS.videoImportFolder,
  IPC_CHANNELS.videoList,
  IPC_CHANNELS.videoGet,
  IPC_CHANNELS.videoDelete,
  IPC_CHANNELS.videoGetAssets,
  IPC_CHANNELS.backendExportVideo,
  IPC_CHANNELS.transcriptList,
  IPC_CHANNELS.transcriptGet,
  IPC_CHANNELS.transcriptGetSegments,
  IPC_CHANNELS.transcriptGetSpeakers,
  IPC_CHANNELS.transcriptGetTranslations,
  IPC_CHANNELS.transcriptGetTtsOutputs,
  IPC_CHANNELS.transcriptUpdateTranslation,
  IPC_CHANNELS.settingsGet,
  IPC_CHANNELS.settingsUpdate,
  IPC_CHANNELS.backendListProviders,
  IPC_CHANNELS.backendGetProviderHealth,
  IPC_CHANNELS.backendTestProvider,
  IPC_CHANNELS.dialogOpenProject,
  IPC_CHANNELS.dialogSaveProject,
  IPC_CHANNELS.dialogImportVideos,
  IPC_CHANNELS.dialogSelectExportFolder,
  IPC_CHANNELS.dialogSelectImportFolder,
] as const;

const DIALOG_CHANNEL_MOCKS = [
  [IPC_CHANNELS.dialogOpenProject, mocks.showOpenProjectDialog],
  [IPC_CHANNELS.dialogSaveProject, mocks.showSaveProjectDialog],
  [IPC_CHANNELS.dialogImportVideos, mocks.showImportVideosDialog],
  [IPC_CHANNELS.dialogSelectExportFolder, mocks.showExportFolderDialog],
  [IPC_CHANNELS.dialogSelectImportFolder, mocks.showImportFolderDialog],
] as const;

beforeEach(() => {
  mocks.getFocusedWindow.mockReturnValue(null);
  mocks.getAllWindows.mockReturnValue([]);
  mocks.clientGet.mockResolvedValue({
    ok: true,
    data: { status: 200, payload: {} },
  });
  mocks.clientPost.mockResolvedValue(proxiedProject);
  mocks.clientPatch.mockResolvedValue(proxiedProject);
  mocks.clientDelete.mockResolvedValue({
    ok: true,
    data: { status: 200, payload: { success: true, data: null, meta: {} } },
  });
  for (const [, dialogMock] of DIALOG_CHANNEL_MOCKS) {
    dialogMock.mockResolvedValue({ ok: true, data: { cancelled: true } });
  }
  mocks.collectVideoFiles.mockResolvedValue({
    ok: true,
    value: { files: ["/videos/episode-1.mp4"], unreadableDirectoryCount: 0 },
  });
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("registerIpcHandlers", () => {
  it("registers a handler for every implemented contract channel", () => {
    register();
    const registered = mocks.ipcHandle.mock.calls.map(
      (call) => call[0] as string,
    );
    expect(registered.sort()).toEqual([...IMPLEMENTED_CHANNELS].sort());
  });
});

describe("sender validation", () => {
  it.each([...IMPLEMENTED_CHANNELS])(
    "%s rejects a non-main frame with IPC_SENDER_REJECTED",
    async (channel) => {
      register();
      const result = await invoke(channel, subFrameEvent());
      expect(result).toEqual({
        ok: false,
        error: {
          code: "IPC_SENDER_REJECTED",
          message: "The request came from an untrusted sender.",
          recoverable: false,
        },
      });
    },
  );

  it.each([...IMPLEMENTED_CHANNELS])(
    "%s rejects an untrusted origin with IPC_SENDER_REJECTED",
    async (channel) => {
      register();
      const result = await invoke(channel, untrustedOriginEvent());
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_SENDER_REJECTED" },
      });
    },
  );

  it("does no backend or dialog work for rejected senders", async () => {
    const store = register();
    await invoke(IPC_CHANNELS.backendGetHealth, untrustedOriginEvent());
    await invoke(IPC_CHANNELS.backendGetSystem, subFrameEvent());
    await invoke(IPC_CHANNELS.backendGetSystemMetrics, subFrameEvent());
    await invoke(IPC_CHANNELS.backendListProjects, untrustedOriginEvent());
    await invoke(IPC_CHANNELS.backendCreateProject, untrustedOriginEvent(), createPayload);
    await invoke(IPC_CHANNELS.projectOpen, untrustedOriginEvent(), PROJECT_ID);
    await invoke(IPC_CHANNELS.projectSave, subFrameEvent(), PROJECT_ID, {});
    await invoke(IPC_CHANNELS.backendDeleteProject, subFrameEvent(), PROJECT_ID);
    for (const [channel] of DIALOG_CHANNEL_MOCKS) {
      await invoke(channel, untrustedOriginEvent());
    }
    expect(mocks.clientGet).not.toHaveBeenCalled();
    expect(mocks.clientPost).not.toHaveBeenCalled();
    expect(mocks.clientPatch).not.toHaveBeenCalled();
    expect(mocks.clientDelete).not.toHaveBeenCalled();
    expect(store.getActive()).toBeNull();
    for (const [, dialogMock] of DIALOG_CHANNEL_MOCKS) {
      expect(dialogMock).not.toHaveBeenCalled();
    }
  });

  it("trusts only the packaged renderer file URL in production", async () => {
    register(createConfig({ isDev: false }));

    const fromDevServer = await invoke(
      IPC_CHANNELS.backendGetStatus,
      trustedEvent(`${DEV_SERVER_URL}/`),
    );
    expect(fromDevServer).toMatchObject({
      ok: false,
      error: { code: "IPC_SENDER_REJECTED" },
    });

    const fromPackagedRenderer = await invoke(
      IPC_CHANNELS.backendGetStatus,
      trustedEvent(`file://${RENDERER_INDEX_PATH}`),
    );
    expect(fromPackagedRenderer).toEqual({ ok: true, data: backendStatus });
  });
});

describe("backend channels", () => {
  it("backend:get-status returns the manager snapshot in the IpcResult envelope", async () => {
    register();
    const result = await invoke(IPC_CHANNELS.backendGetStatus, trustedEvent());
    expect(result).toEqual({ ok: true, data: backendStatus });
  });

  it("backend:get-health proxies /health with the part 20 health timeout (5s)", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, requestId: "req-9", payload: { success: true } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.backendGetHealth, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/health",
      HEALTH_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:get-system proxies /system with the part 20 API timeout (30s)", async () => {
    register();
    const result = await invoke(IPC_CHANNELS.backendGetSystem, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/system",
      API_TIMEOUT_MS,
    );
    expect(result).toMatchObject({ ok: true });
  });

  it("backend:get-system-metrics proxies /system/metrics with the part 20 API timeout (30s)", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendGetSystemMetrics,
      trustedEvent(),
    );

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/system/metrics",
      API_TIMEOUT_MS,
    );
    expect(result).toMatchObject({ ok: true });
  });

  it("forwards structured transport errors from the backend client untouched", async () => {
    register();
    const failure = {
      ok: false,
      error: {
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      },
    };
    mocks.clientGet.mockResolvedValue(failure);

    const result = await invoke(IPC_CHANNELS.backendGetHealth, trustedEvent());
    expect(result).toEqual(failure);
  });
});

describe("project data proxy channels", () => {
  it("backend:list-projects proxies GET /projects with the part 20 API timeout (30s)", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, requestId: "req-2", payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.backendListProjects, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/projects",
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:list-projects rejects unexpected payloads with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendListProjects,
      trustedEvent(),
      { unexpected: true },
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("backend:create-project posts the validated payload with the API timeout", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendCreateProject,
      trustedEvent(),
      createPayload,
    );
    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      "/projects",
      createPayload,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedProject);
  });

  it("backend:get-project proxies GET /projects/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendGetProject, trustedEvent(), PROJECT_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}`,
      API_TIMEOUT_MS,
    );
  });

  it("backend:update-project patches the validated updates with the API timeout", async () => {
    register();
    const updates = { name: "Renamed", description: null, mark_opened: true };

    const result = await invoke(
      IPC_CHANNELS.backendUpdateProject,
      trustedEvent(),
      PROJECT_ID,
      updates,
    );

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}`,
      updates,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedProject);
  });

  it("transcript:update-translation patches the validated updates with the API timeout", async () => {
    register();
    const updates = { translated_text: "ការបកប្រែថ្មី", reviewed: true };
    mocks.clientPatch.mockResolvedValueOnce(proxiedTranslation);

    const result = await invoke(
      IPC_CHANNELS.transcriptUpdateTranslation,
      trustedEvent(),
      TRANSLATION_ID,
      updates,
    );

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/translations/${TRANSLATION_ID}`,
      updates,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedTranslation);
  });

  const MALFORMED_TRANSLATION_UPDATE_CASES = [
    ["not-a-uuid", { reviewed: true }],
    [TRANSLATION_ID, "not-an-object"],
    [TRANSLATION_ID, { translated_text: "" }],
    [TRANSLATION_ID, { translated_text: 7 }],
    [TRANSLATION_ID, { reviewed: "yes" }],
    [TRANSLATION_ID, { unexpected: true }],
  ] as const;

  it.each(MALFORMED_TRANSLATION_UPDATE_CASES)(
    "transcript:update-translation rejects %s / %j with IPC_INVALID_PAYLOAD",
    async (translationId, updates) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.transcriptUpdateTranslation,
        trustedEvent(),
        translationId,
        updates,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPatch).not.toHaveBeenCalled();
    },
  );

  it("backend:get-project-thumbnail proxies GET /projects/{id}/thumbnail with the API timeout (Phase 17 WP-3; ADR-0017)", async () => {
    register();
    const proxied = {
      ok: true,
      data: {
        status: 200,
        requestId: "req-17",
        payload: {
          success: true,
          data: { content_base64: "ZmFrZS1qcGVn", mime_type: "image/jpeg" },
          meta: {},
        },
      },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(
      IPC_CHANNELS.backendGetProjectThumbnail,
      trustedEvent(),
      PROJECT_ID,
    );

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}/thumbnail`,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:delete-project proxies DELETE /projects/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendDeleteProject, trustedEvent(), PROJECT_ID);
    expect(mocks.clientDelete).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}`,
      API_TIMEOUT_MS,
    );
  });

  const MALFORMED_ID_CASES = [
    [IPC_CHANNELS.backendGetProject, ["not-a-uuid"]],
    [IPC_CHANNELS.backendGetProject, []],
    [IPC_CHANNELS.backendUpdateProject, ["not-a-uuid", {}]],
    [IPC_CHANNELS.backendDeleteProject, [42]],
    [IPC_CHANNELS.backendGetProjectThumbnail, ["not-a-uuid"]],
    [IPC_CHANNELS.backendGetProjectThumbnail, []],
    [IPC_CHANNELS.projectOpen, ["not-a-uuid"]],
    [IPC_CHANNELS.projectSave, ["not-a-uuid", {}]],
  ] as const;

  it.each(MALFORMED_ID_CASES)(
    "%s rejects a malformed project id with IPC_INVALID_PAYLOAD",
    async (channel, args) => {
      register();
      const result = await invoke(channel, trustedEvent(), ...args);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientGet).not.toHaveBeenCalled();
      expect(mocks.clientPatch).not.toHaveBeenCalled();
      expect(mocks.clientDelete).not.toHaveBeenCalled();
    },
  );

  const MALFORMED_CREATE_PAYLOADS = [
    ["non-object payload", "not-an-object"],
    ["blank name", { name: "   ", root_path: "/media/demo" }],
    ["missing root_path", { name: "Demo" }],
    ["relative root_path", { name: "Demo", root_path: "media/demo" }],
    ["null byte in root_path", { name: "Demo", root_path: "/media/\0demo" }],
    ["non-string description", { name: "Demo", root_path: "/media/demo", description: 7 }],
    ["unknown field", { name: "Demo", root_path: "/media/demo", extra: true }],
  ] as const;

  it.each(MALFORMED_CREATE_PAYLOADS)(
    "backend:create-project rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, payload) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.backendCreateProject,
        trustedEvent(),
        payload,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  const MALFORMED_UPDATE_BODIES = [
    ["non-object updates", "rename"],
    ["blank name", { name: "" }],
    ["non-boolean mark_opened", { mark_opened: "yes" }],
    ["non-string description", { description: 7 }],
    ["unknown field", { last_opened_at: "2026-07-06T00:00:00Z" }],
  ] as const;

  it.each(MALFORMED_UPDATE_BODIES)(
    "backend:update-project rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, updates) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.backendUpdateProject,
        trustedEvent(),
        PROJECT_ID,
        updates,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPatch).not.toHaveBeenCalled();
    },
  );

  it("forwards backend error envelopes on the data proxies untouched", async () => {
    register();
    const errorEnvelope = {
      ok: true,
      data: {
        status: 404,
        requestId: "req-3",
        payload: {
          success: false,
          error: {
            code: "PROJECT_NOT_FOUND",
            message: "The requested project does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(errorEnvelope);

    const result = await invoke(
      IPC_CHANNELS.backendGetProject,
      trustedEvent(),
      PROJECT_ID,
    );
    expect(result).toEqual(errorEnvelope);
  });
});

describe("project shell commands", () => {
  it("project:create posts to /projects and never touches active state", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);

    const result = await invoke(
      IPC_CHANNELS.projectCreate,
      trustedEvent(),
      createPayload,
    );

    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      "/projects",
      createPayload,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedProject);
    expect(store.getActive()).toBeNull();
    expect(window.setTitle).not.toHaveBeenCalled();
  });

  it("project:create rejects malformed payloads with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(IPC_CHANNELS.projectCreate, trustedEvent(), {
      name: "Demo",
      root_path: "relative/path",
    });
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientPost).not.toHaveBeenCalled();
  });

  it("project:open patches mark_opened, records the active project, and titles the window", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);

    const result = await invoke(IPC_CHANNELS.projectOpen, trustedEvent(), PROJECT_ID);

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}`,
      { mark_opened: true },
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedProject);
    expect(store.getActive()).toEqual({
      id: PROJECT_ID,
      name: "Demo Project",
      rootPath: "/media/demo",
    });
    expect(window.setTitle).toHaveBeenCalledExactlyOnceWith(
      "Demo Project — KhmerDub Studio",
    );
  });

  it("project:open forwards a backend error envelope and leaves state untouched", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);
    const notFound = {
      ok: true,
      data: {
        status: 404,
        requestId: "req-4",
        payload: {
          success: false,
          error: {
            code: "PROJECT_NOT_FOUND",
            message: "The requested project does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPatch.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.projectOpen, trustedEvent(), PROJECT_ID);

    expect(result).toEqual(notFound);
    expect(store.getActive()).toBeNull();
    expect(window.setTitle).not.toHaveBeenCalled();
  });

  it("project:open forwards transport failures and leaves state untouched", async () => {
    const store = register();
    const failure = {
      ok: false,
      error: {
        code: "REQUEST_TIMEOUT",
        message: "The backend did not respond in time.",
        recoverable: true,
      },
    };
    mocks.clientPatch.mockResolvedValue(failure);

    const result = await invoke(IPC_CHANNELS.projectOpen, trustedEvent(), PROJECT_ID);

    expect(result).toEqual(failure);
    expect(store.getActive()).toBeNull();
  });

  it("project:open maps a success envelope without a project to INVALID_RESPONSE", async () => {
    const store = register();
    mocks.clientPatch.mockResolvedValue({
      ok: true,
      data: { status: 200, payload: { success: true, data: { id: 1 } } },
    });

    const result = await invoke(IPC_CHANNELS.projectOpen, trustedEvent(), PROJECT_ID);

    expect(result).toEqual({
      ok: false,
      error: {
        code: "INVALID_RESPONSE",
        message: "The backend response did not contain a project.",
        recoverable: false,
      },
    });
    expect(store.getActive()).toBeNull();
  });

  it("project:save flushes pending edits through PATCH", async () => {
    register();
    const edits = { name: "Renamed", description: null };

    const result = await invoke(
      IPC_CHANNELS.projectSave,
      trustedEvent(),
      PROJECT_ID,
      edits,
    );

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      `/projects/${PROJECT_ID}`,
      edits,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedProject);
  });

  it("project:save rejects the mark_opened recency trigger (saving is not opening)", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.projectSave,
      trustedEvent(),
      PROJECT_ID,
      { mark_opened: true },
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientPatch).not.toHaveBeenCalled();
  });

  it("project:save refreshes the active project and title when saving the open project", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);
    store.setActive({ id: PROJECT_ID, name: "Old Name", rootPath: "/media/demo" });
    mocks.clientPatch.mockResolvedValue({
      ok: true,
      data: {
        status: 200,
        payload: {
          success: true,
          data: { ...projectRecord, name: "Renamed" },
          meta: {},
        },
      },
    });

    await invoke(IPC_CHANNELS.projectSave, trustedEvent(), PROJECT_ID, {
      name: "Renamed",
    });

    expect(store.getActive()).toEqual({
      id: PROJECT_ID,
      name: "Renamed",
      rootPath: "/media/demo",
    });
    expect(window.setTitle).toHaveBeenCalledExactlyOnceWith(
      "Renamed — KhmerDub Studio",
    );
  });

  it("project:save leaves the active project alone when saving another project", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);
    const active = { id: OTHER_PROJECT_ID, name: "Other", rootPath: "/media/other" };
    store.setActive(active);

    await invoke(IPC_CHANNELS.projectSave, trustedEvent(), PROJECT_ID, {
      name: "Renamed",
    });

    expect(store.getActive()).toEqual(active);
    expect(window.setTitle).not.toHaveBeenCalled();
  });

  it("project:save forwards backend errors and leaves the active project untouched", async () => {
    const store = register();
    const active = { id: PROJECT_ID, name: "Old Name", rootPath: "/media/demo" };
    store.setActive(active);
    const failure = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "PROJECT_NOT_FOUND",
            message: "The requested project does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPatch.mockResolvedValue(failure);

    const result = await invoke(
      IPC_CHANNELS.projectSave,
      trustedEvent(),
      PROJECT_ID,
      { name: "Renamed" },
    );

    expect(result).toEqual(failure);
    expect(store.getActive()).toEqual(active);
  });

  it("project:close clears the active project and restores the default title", async () => {
    const store = register();
    const window = fakeWindow();
    mocks.getAllWindows.mockReturnValue([window]);
    store.setActive({ id: PROJECT_ID, name: "Demo Project", rootPath: "/media/demo" });

    const result = await invoke(IPC_CHANNELS.projectClose, trustedEvent());

    expect(result).toEqual({ ok: true, data: null });
    expect(store.getActive()).toBeNull();
    expect(window.setTitle).toHaveBeenCalledExactlyOnceWith("KhmerDub Studio");
  });

  it("project:close is idempotent when no project is open", async () => {
    const store = register();
    const result = await invoke(IPC_CHANNELS.projectClose, trustedEvent());
    expect(result).toEqual({ ok: true, data: null });
    expect(store.getActive()).toBeNull();
  });

  it("project:close rejects unexpected payloads with IPC_INVALID_PAYLOAD", async () => {
    const store = register();
    store.setActive({ id: PROJECT_ID, name: "Demo Project", rootPath: "/media/demo" });

    const result = await invoke(IPC_CHANNELS.projectClose, trustedEvent(), PROJECT_ID);

    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(store.getActive()).not.toBeNull();
  });

  it("skips destroyed windows when applying the title", async () => {
    register();
    const destroyed = { isDestroyed: () => true, setTitle: vi.fn() };
    const live = fakeWindow();
    mocks.getAllWindows.mockReturnValue([destroyed, live]);

    await invoke(IPC_CHANNELS.projectOpen, trustedEvent(), PROJECT_ID);

    expect(destroyed.setTitle).not.toHaveBeenCalled();
    expect(live.setTitle).toHaveBeenCalledOnce();
  });
});

describe("queue action channels", () => {
  const JOB_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";

  const jobEnvelope = {
    success: true,
    data: {
      id: JOB_ID,
      video_id: "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f",
      status: "waiting",
      stage: "validate",
      progress: 0,
      priority: 10,
      retry_count: 0,
      error_code: null,
      error_message: null,
      created_at: "2026-07-06T00:00:00Z",
      updated_at: "2026-07-06T00:00:00Z",
    },
    meta: {},
  };
  const proxiedJob = {
    ok: true,
    data: { status: 200, requestId: "req-5", payload: jobEnvelope },
  };

  const QUEUE_ACTION_CASES = [
    [IPC_CHANNELS.queueStart, "start"],
    [IPC_CHANNELS.queuePause, "pause"],
    [IPC_CHANNELS.queueResume, "resume"],
    [IPC_CHANNELS.queueCancel, "cancel"],
    [IPC_CHANNELS.queueRetry, "retry"],
  ] as const;

  it.each(QUEUE_ACTION_CASES)(
    "%s posts { job_id } to /queue/%s with the API timeout",
    async (channel, action) => {
      register();
      mocks.clientPost.mockResolvedValue(proxiedJob);

      const result = await invoke(channel, trustedEvent(), JOB_ID);

      expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
        `/queue/${action}`,
        { job_id: JOB_ID },
        API_TIMEOUT_MS,
      );
      expect(result).toEqual(proxiedJob);
    },
  );

  it.each(QUEUE_ACTION_CASES)(
    "%s rejects a malformed job id with IPC_INVALID_PAYLOAD",
    async (channel) => {
      register();
      const result = await invoke(channel, trustedEvent(), "not-a-uuid");
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  it.each(QUEUE_ACTION_CASES)(
    "%s rejects a missing job id with IPC_INVALID_PAYLOAD",
    async (channel) => {
      register();
      const result = await invoke(channel, trustedEvent());
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  it("forwards a backend transition error (e.g. QUEUE_BUSY) untouched", async () => {
    register();
    const conflict = {
      ok: true,
      data: {
        status: 409,
        payload: {
          success: false,
          error: { code: "QUEUE_BUSY", message: "Job is busy.", recoverable: true },
        },
      },
    };
    mocks.clientPost.mockResolvedValue(conflict);

    const result = await invoke(IPC_CHANNELS.queueStart, trustedEvent(), JOB_ID);

    expect(result).toEqual(conflict);
  });
});

describe("job / queue-status data proxy channels", () => {
  const JOB_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";

  it("backend:list-jobs proxies GET /jobs with no filter by default", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.backendListJobs, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith("/jobs", API_TIMEOUT_MS);
    expect(result).toEqual(proxied);
  });

  it("backend:list-jobs applies a valid ADR-0008 status filter", async () => {
    register();
    await invoke(IPC_CHANNELS.backendListJobs, trustedEvent(), "waiting");
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/jobs?status=waiting",
      API_TIMEOUT_MS,
    );
  });

  it("backend:list-jobs rejects an invalid status filter with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendListJobs,
      trustedEvent(),
      "not-a-status",
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("backend:get-job proxies GET /jobs/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendGetJob, trustedEvent(), JOB_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/jobs/${JOB_ID}`,
      API_TIMEOUT_MS,
    );
  });

  it("backend:get-job-logs proxies GET /jobs/{id}/logs with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendGetJobLogs, trustedEvent(), JOB_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/jobs/${JOB_ID}/logs`,
      API_TIMEOUT_MS,
    );
  });

  it("backend:get-job-stages proxies GET /jobs/{id}/stages with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendGetJobStages, trustedEvent(), JOB_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/jobs/${JOB_ID}/stages`,
      API_TIMEOUT_MS,
    );
  });

  it("backend:get-job-render-jobs proxies GET /jobs/{id}/render-jobs with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.backendGetJobRenderJobs, trustedEvent(), JOB_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/jobs/${JOB_ID}/render-jobs`,
      API_TIMEOUT_MS,
    );
  });

  const MALFORMED_JOB_ID_CASES = [
    [IPC_CHANNELS.backendGetJob, ["not-a-uuid"]],
    [IPC_CHANNELS.backendGetJob, []],
    [IPC_CHANNELS.backendGetJobLogs, ["not-a-uuid"]],
    [IPC_CHANNELS.backendGetJobStages, [42]],
    [IPC_CHANNELS.backendGetJobRenderJobs, ["not-a-uuid"]],
  ] as const;

  it.each(MALFORMED_JOB_ID_CASES)(
    "%s rejects a malformed job id with IPC_INVALID_PAYLOAD",
    async (channel, args) => {
      register();
      const result = await invoke(channel, trustedEvent(), ...args);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientGet).not.toHaveBeenCalled();
    },
  );

  it("backend:get-queue-status proxies GET /queue/status with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: {
        status: 200,
        payload: {
          success: true,
          data: { counts_by_status: {}, running_job_ids: {}, waiting_count: 0 },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.backendGetQueueStatus, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/queue/status",
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:get-queue-status rejects unexpected payloads with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendGetQueueStatus,
      trustedEvent(),
      { unexpected: true },
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("forwards backend error envelopes on the job proxies untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "JOB_NOT_FOUND",
            message: "The requested job does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.backendGetJob, trustedEvent(), JOB_ID);
    expect(result).toEqual(notFound);
  });
});

describe("video import channels (Phase 7 WP-3)", () => {
  const VIDEO_ID = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";

  const importEnvelope = {
    success: true,
    data: { imported: [], skipped: [] },
    meta: {},
  };
  const proxiedImport = {
    ok: true,
    data: { status: 200, requestId: "req-7", payload: importEnvelope },
  };

  const importPayload = {
    project_id: PROJECT_ID,
    paths: ["/videos/episode-1.mp4", "/videos/episode-2.mkv"],
  };

  it("video:import posts the validated batch to /videos/import with the API timeout", async () => {
    register();
    mocks.clientPost.mockResolvedValue(proxiedImport);

    const result = await invoke(IPC_CHANNELS.videoImport, trustedEvent(), importPayload);

    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      "/videos/import",
      importPayload,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedImport);
  });

  const MALFORMED_IMPORT_PAYLOADS = [
    ["non-object payload", "not-an-object"],
    ["malformed project_id", { project_id: "nope", paths: ["/videos/a.mp4"] }],
    ["empty paths", { project_id: PROJECT_ID, paths: [] }],
    ["relative path entry", { project_id: PROJECT_ID, paths: ["videos/a.mp4"] }],
    [
      "null-byte path entry",
      { project_id: PROJECT_ID, paths: ["/videos/a.mp4\0"] },
    ],
    [
      "unknown field",
      { project_id: PROJECT_ID, paths: ["/videos/a.mp4"], extra: 1 },
    ],
  ] as const;

  it.each(MALFORMED_IMPORT_PAYLOADS)(
    "video:import rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, payload) => {
      register();
      const result = await invoke(IPC_CHANNELS.videoImport, trustedEvent(), payload);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  it("video:import forwards backend error envelopes untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "PROJECT_NOT_FOUND",
            message: "The requested project does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPost.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.videoImport, trustedEvent(), importPayload);
    expect(result).toEqual(notFound);
  });

  it("video:import-folder walks the directory and submits one batch to /videos/import", async () => {
    register();
    mocks.clientPost.mockResolvedValue(proxiedImport);
    mocks.collectVideoFiles.mockResolvedValue({
      ok: true,
      value: {
        files: ["/videos/season-1/a.mp4", "/videos/season-1/b.mkv"],
        unreadableDirectoryCount: 0,
      },
    });

    const result = await invoke(IPC_CHANNELS.videoImportFolder, trustedEvent(), {
      project_id: PROJECT_ID,
      directory: "/videos/season-1",
    });

    expect(mocks.collectVideoFiles).toHaveBeenCalledExactlyOnceWith(
      "/videos/season-1",
    );
    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      "/videos/import",
      {
        project_id: PROJECT_ID,
        paths: ["/videos/season-1/a.mp4", "/videos/season-1/b.mkv"],
      },
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedImport);
  });

  it("video:import-folder forwards a failed walk without calling the backend", async () => {
    register();
    const walkError = {
      ok: false,
      error: {
        code: "FOLDER_UNREADABLE",
        message: "The selected folder could not be read.",
        details: { reason: "ENOENT" },
        recoverable: true,
      },
    };
    mocks.collectVideoFiles.mockResolvedValue(walkError);

    const result = await invoke(IPC_CHANNELS.videoImportFolder, trustedEvent(), {
      project_id: PROJECT_ID,
      directory: "/videos/missing",
    });

    expect(result).toEqual(walkError);
    expect(mocks.clientPost).not.toHaveBeenCalled();
  });

  it("video:import-folder maps an empty walk to NO_VIDEOS_FOUND without a backend call", async () => {
    register();
    mocks.collectVideoFiles.mockResolvedValue({
      ok: true,
      value: { files: [], unreadableDirectoryCount: 0 },
    });

    const result = await invoke(IPC_CHANNELS.videoImportFolder, trustedEvent(), {
      project_id: PROJECT_ID,
      directory: "/videos/empty",
    });

    expect(result).toEqual({
      ok: false,
      error: {
        code: "NO_VIDEOS_FOUND",
        message: "The selected folder contains no supported video files.",
        recoverable: true,
      },
    });
    expect(mocks.clientPost).not.toHaveBeenCalled();
  });

  it("video:import-folder rejects a malformed payload before walking", async () => {
    register();
    const result = await invoke(IPC_CHANNELS.videoImportFolder, trustedEvent(), {
      project_id: PROJECT_ID,
      directory: "relative/folder",
    });
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.collectVideoFiles).not.toHaveBeenCalled();
    expect(mocks.clientPost).not.toHaveBeenCalled();
  });

  it("video:list proxies GET /videos?project_id= with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.videoList, trustedEvent(), PROJECT_ID);

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/videos?project_id=${PROJECT_ID}`,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("video:get proxies GET /videos/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.videoGet, trustedEvent(), VIDEO_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/videos/${VIDEO_ID}`,
      API_TIMEOUT_MS,
    );
  });

  it("video:delete proxies DELETE /videos/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.videoDelete, trustedEvent(), VIDEO_ID);
    expect(mocks.clientDelete).toHaveBeenCalledExactlyOnceWith(
      `/videos/${VIDEO_ID}`,
      API_TIMEOUT_MS,
    );
  });

  it("video:get-assets proxies GET /videos/{id}/assets with the API timeout (ADR-0010)", async () => {
    register();
    await invoke(IPC_CHANNELS.videoGetAssets, trustedEvent(), VIDEO_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/videos/${VIDEO_ID}/assets`,
      API_TIMEOUT_MS,
    );
  });

  const MALFORMED_VIDEO_ID_CASES = [
    [IPC_CHANNELS.videoList, ["not-a-uuid"]],
    [IPC_CHANNELS.videoList, []],
    [IPC_CHANNELS.videoGet, ["not-a-uuid"]],
    [IPC_CHANNELS.videoGet, []],
    [IPC_CHANNELS.videoDelete, [42]],
    [IPC_CHANNELS.videoGetAssets, ["not-a-uuid"]],
    [IPC_CHANNELS.videoGetAssets, []],
  ] as const;

  it.each(MALFORMED_VIDEO_ID_CASES)(
    "%s rejects a malformed id with IPC_INVALID_PAYLOAD",
    async (channel, args) => {
      register();
      const result = await invoke(channel, trustedEvent(), ...args);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientGet).not.toHaveBeenCalled();
      expect(mocks.clientDelete).not.toHaveBeenCalled();
    },
  );

  it("video:get forwards a VIDEO_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "VIDEO_NOT_FOUND",
            message: "The requested video does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.videoGet, trustedEvent(), VIDEO_ID);
    expect(result).toEqual(notFound);
  });
});

describe("user export channel (Phase 18 WP-3; ADR-0018)", () => {
  const VIDEO_ID = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";

  const exportEnvelope = {
    success: true,
    data: {
      artifacts: [
        {
          artifact: "mp4",
          success: true,
          filename: "episode-1.mp4",
          overwritten: false,
          reason: null,
        },
      ],
    },
    meta: {},
  };
  const proxiedExport = {
    ok: true,
    data: { status: 200, requestId: "req-18", payload: exportEnvelope },
  };

  const exportPayload = {
    destination_path: "/exports/episode-1",
    artifacts: ["mp4", "srt"],
    subtitle_mode: "khmer",
  };

  it("backend:export-video posts the validated payload to /videos/{id}/export with the API timeout", async () => {
    register();
    mocks.clientPost.mockResolvedValue(proxiedExport);

    const result = await invoke(
      IPC_CHANNELS.backendExportVideo,
      trustedEvent(),
      VIDEO_ID,
      exportPayload,
    );

    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      `/videos/${VIDEO_ID}/export`,
      exportPayload,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxiedExport);
  });

  const MALFORMED_EXPORT_ARGS = [
    ["malformed video id", ["nope", exportPayload]],
    ["missing payload", [VIDEO_ID]],
    ["non-object payload", [VIDEO_ID, "not-an-object"]],
    [
      "relative destination",
      [VIDEO_ID, { ...exportPayload, destination_path: "exports/out" }],
    ],
    ["empty artifacts", [VIDEO_ID, { ...exportPayload, artifacts: [] }]],
    [
      "unknown artifact",
      [VIDEO_ID, { ...exportPayload, artifacts: ["mp4", "avi"] }],
    ],
    [
      "unknown subtitle mode",
      [VIDEO_ID, { ...exportPayload, subtitle_mode: "english" }],
    ],
    ["unknown field", [VIDEO_ID, { ...exportPayload, re_encode: true }]],
  ] as const;

  it.each(MALFORMED_EXPORT_ARGS)(
    "backend:export-video rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, args) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.backendExportVideo,
        trustedEvent(),
        ...args,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  it("backend:export-video forwards backend error envelopes untouched (EXPORT_NOT_READY)", async () => {
    register();
    const notReady = {
      ok: true,
      data: {
        status: 409,
        payload: {
          success: false,
          error: {
            code: "EXPORT_NOT_READY",
            message: "The video has no completed render to export yet.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPost.mockResolvedValue(notReady);

    const result = await invoke(
      IPC_CHANNELS.backendExportVideo,
      trustedEvent(),
      VIDEO_ID,
      exportPayload,
    );
    expect(result).toEqual(notReady);
  });
});

describe("transcript data proxy channels (Phase 9 WP-4; ADR-0011)", () => {
  const TRANSCRIPT_ID = "9c8b7a6f-5e4d-4c3b-8a1f-0e2d3c4b5a6f";
  const VIDEO_ID = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d";

  it("transcript:list proxies GET /transcripts?video_id= with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.transcriptList, trustedEvent(), VIDEO_ID);

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts?video_id=${VIDEO_ID}`,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("transcript:get proxies GET /transcripts/{id} with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.transcriptGet, trustedEvent(), TRANSCRIPT_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/${TRANSCRIPT_ID}`,
      API_TIMEOUT_MS,
    );
  });

  it("transcript:get-segments proxies GET /transcripts/{id}/segments with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.transcriptGetSegments, trustedEvent(), TRANSCRIPT_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/${TRANSCRIPT_ID}/segments`,
      API_TIMEOUT_MS,
    );
  });

  it("transcript:get-speakers proxies GET /transcripts/{id}/speakers with the API timeout", async () => {
    register();
    await invoke(IPC_CHANNELS.transcriptGetSpeakers, trustedEvent(), TRANSCRIPT_ID);
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/${TRANSCRIPT_ID}/speakers`,
      API_TIMEOUT_MS,
    );
  });

  it("transcript:get-translations proxies GET /transcripts/{id}/translations with the API timeout", async () => {
    register();
    await invoke(
      IPC_CHANNELS.transcriptGetTranslations,
      trustedEvent(),
      TRANSCRIPT_ID,
    );
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/${TRANSCRIPT_ID}/translations`,
      API_TIMEOUT_MS,
    );
  });

  it("transcript:get-tts-outputs proxies GET /transcripts/{id}/tts-outputs with the API timeout", async () => {
    register();
    await invoke(
      IPC_CHANNELS.transcriptGetTtsOutputs,
      trustedEvent(),
      TRANSCRIPT_ID,
    );
    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      `/transcripts/${TRANSCRIPT_ID}/tts-outputs`,
      API_TIMEOUT_MS,
    );
  });

  const MALFORMED_TRANSCRIPT_ID_CASES = [
    [IPC_CHANNELS.transcriptList, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptList, []],
    [IPC_CHANNELS.transcriptGet, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptGet, []],
    [IPC_CHANNELS.transcriptGetSegments, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptGetSegments, []],
    [IPC_CHANNELS.transcriptGetSpeakers, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptGetSpeakers, []],
    [IPC_CHANNELS.transcriptGetTranslations, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptGetTranslations, []],
    [IPC_CHANNELS.transcriptGetTtsOutputs, ["not-a-uuid"]],
    [IPC_CHANNELS.transcriptGetTtsOutputs, []],
  ] as const;

  it.each(MALFORMED_TRANSCRIPT_ID_CASES)(
    "%s rejects a malformed id with IPC_INVALID_PAYLOAD",
    async (channel, args) => {
      register();
      const result = await invoke(channel, trustedEvent(), ...args);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientGet).not.toHaveBeenCalled();
    },
  );

  it("transcript:get forwards a TRANSCRIPT_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "TRANSCRIPT_NOT_FOUND",
            message: "The requested transcript does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.transcriptGet, trustedEvent(), TRANSCRIPT_ID);
    expect(result).toEqual(notFound);
  });

  it("transcript:list forwards a VIDEO_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "VIDEO_NOT_FOUND",
            message: "The requested video does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.transcriptList, trustedEvent(), VIDEO_ID);
    expect(result).toEqual(notFound);
  });

  it("transcript:get-speakers forwards a TRANSCRIPT_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "TRANSCRIPT_NOT_FOUND",
            message: "The requested transcript does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(
      IPC_CHANNELS.transcriptGetSpeakers,
      trustedEvent(),
      TRANSCRIPT_ID,
    );
    expect(result).toEqual(notFound);
  });

  it("transcript:get-translations forwards a TRANSCRIPT_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "TRANSCRIPT_NOT_FOUND",
            message: "The requested transcript does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(
      IPC_CHANNELS.transcriptGetTranslations,
      trustedEvent(),
      TRANSCRIPT_ID,
    );
    expect(result).toEqual(notFound);
  });

  it("transcript:get-tts-outputs forwards a TRANSCRIPT_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "TRANSCRIPT_NOT_FOUND",
            message: "The requested transcript does not exist.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientGet.mockResolvedValue(notFound);

    const result = await invoke(
      IPC_CHANNELS.transcriptGetTtsOutputs,
      trustedEvent(),
      TRANSCRIPT_ID,
    );
    expect(result).toEqual(notFound);
  });
});

describe("settings channels (WP-3; ADR-0019)", () => {
  it("settings:get proxies GET /settings with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.settingsGet, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/settings",
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("settings:get rejects an unexpected payload with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(IPC_CHANNELS.settingsGet, trustedEvent(), {
      unexpected: true,
    });
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("settings:update patches the validated payload with the API timeout", async () => {
    register();
    const patch = { queue_max_retries: 5, ui_theme: "dark", preserve_intermediate_media: null };
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientPatch.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.settingsUpdate, trustedEvent(), patch);

    expect(mocks.clientPatch).toHaveBeenCalledExactlyOnceWith(
      "/settings",
      patch,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  const MALFORMED_SETTINGS_UPDATE_CASES = [
    ["no arguments", []],
    ["two arguments", [{ a: 1 }, { b: 2 }]],
    ["non-object payload", ["not-an-object"]],
    ["empty payload", [{}]],
    ["blank key", [{ "": 5 }]],
    ["array value", [{ queue_max_retries: [5] }]],
    ["object value", [{ queue_max_retries: { nested: true } }]],
  ] as const;

  it.each(MALFORMED_SETTINGS_UPDATE_CASES)(
    "settings:update rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, args) => {
      register();
      const result = await invoke(IPC_CHANNELS.settingsUpdate, trustedEvent(), ...args);
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPatch).not.toHaveBeenCalled();
    },
  );

  it("settings:update forwards a 422 UNKNOWN_SETTING_KEY envelope untouched", async () => {
    register();
    const unknownKey = {
      ok: true,
      data: {
        status: 422,
        payload: {
          success: false,
          error: {
            code: "UNKNOWN_SETTING_KEY",
            message: "Unknown setting key: bogus_key.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPatch.mockResolvedValue(unknownKey);

    const result = await invoke(IPC_CHANNELS.settingsUpdate, trustedEvent(), {
      bogus_key: 1,
    });
    expect(result).toEqual(unknownKey);
  });
});

describe("provider data proxy channels (WP-3; ADR-0019)", () => {
  it("backend:list-providers proxies GET /providers with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(IPC_CHANNELS.backendListProviders, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/providers",
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:list-providers rejects an unexpected payload with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendListProviders,
      trustedEvent(),
      { unexpected: true },
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("backend:get-provider-health proxies GET /providers/health with the API timeout", async () => {
    register();
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: [] } },
    };
    mocks.clientGet.mockResolvedValue(proxied);

    const result = await invoke(
      IPC_CHANNELS.backendGetProviderHealth,
      trustedEvent(),
    );

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/providers/health",
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  it("backend:get-provider-health rejects an unexpected payload with IPC_INVALID_PAYLOAD", async () => {
    register();
    const result = await invoke(
      IPC_CHANNELS.backendGetProviderHealth,
      trustedEvent(),
      { unexpected: true },
    );
    expect(result).toMatchObject({
      ok: false,
      error: { code: "IPC_INVALID_PAYLOAD" },
    });
    expect(mocks.clientGet).not.toHaveBeenCalled();
  });

  it("backend:test-provider posts the validated payload with the API timeout", async () => {
    register();
    const payload = { provider_id: "faster-whisper" };
    const proxied = {
      ok: true,
      data: { status: 200, payload: { success: true, data: {} } },
    };
    mocks.clientPost.mockResolvedValue(proxied);

    const result = await invoke(
      IPC_CHANNELS.backendTestProvider,
      trustedEvent(),
      payload,
    );

    expect(mocks.clientPost).toHaveBeenCalledExactlyOnceWith(
      "/providers/test",
      payload,
      API_TIMEOUT_MS,
    );
    expect(result).toEqual(proxied);
  });

  const MALFORMED_TEST_PROVIDER_CASES = [
    ["no arguments", []],
    ["two arguments", [{ provider_id: "a" }, { provider_id: "b" }]],
    ["non-object payload", ["not-an-object"]],
    ["missing provider_id", [{}]],
    ["blank provider_id", [{ provider_id: "  " }]],
    ["non-string provider_id", [{ provider_id: 7 }]],
    ["unexpected field", [{ provider_id: "faster-whisper", extra: true }]],
  ] as const;

  it.each(MALFORMED_TEST_PROVIDER_CASES)(
    "backend:test-provider rejects %s with IPC_INVALID_PAYLOAD",
    async (_label, args) => {
      register();
      const result = await invoke(
        IPC_CHANNELS.backendTestProvider,
        trustedEvent(),
        ...args,
      );
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_INVALID_PAYLOAD" },
      });
      expect(mocks.clientPost).not.toHaveBeenCalled();
    },
  );

  it("backend:test-provider forwards a 404 PROVIDER_NOT_FOUND envelope untouched", async () => {
    register();
    const notFound = {
      ok: true,
      data: {
        status: 404,
        payload: {
          success: false,
          error: {
            code: "PROVIDER_NOT_FOUND",
            message: "No provider registered with id 'bogus'.",
            recoverable: true,
          },
        },
      },
    };
    mocks.clientPost.mockResolvedValue(notFound);

    const result = await invoke(IPC_CHANNELS.backendTestProvider, trustedEvent(), {
      provider_id: "bogus",
    });
    expect(result).toEqual(notFound);
  });
});

describe("dialog channels", () => {
  it.each([...DIALOG_CHANNEL_MOCKS])(
    "%s forwards the focused window to the dialog module",
    async (channel, dialogMock) => {
      const focusedWindow = { id: 1 };
      mocks.getFocusedWindow.mockReturnValue(focusedWindow);
      register();

      const result = await invoke(channel, trustedEvent());

      expect(dialogMock).toHaveBeenCalledExactlyOnceWith(focusedWindow);
      expect(result).toEqual({ ok: true, data: { cancelled: true } });
    },
  );

  it.each([...DIALOG_CHANNEL_MOCKS])(
    "%s rejects unexpected payloads with IPC_INVALID_PAYLOAD",
    async (channel, dialogMock) => {
      register();

      const result = await invoke(channel, trustedEvent(), {
        unexpected: true,
      });

      expect(result).toEqual({
        ok: false,
        error: {
          code: "IPC_INVALID_PAYLOAD",
          message: "This channel does not accept a payload.",
          recoverable: false,
        },
      });
      expect(dialogMock).not.toHaveBeenCalled();
    },
  );

  it("passes a null parent through when no window has focus", async () => {
    register();
    await invoke(IPC_CHANNELS.dialogOpenProject, trustedEvent());
    expect(mocks.showOpenProjectDialog).toHaveBeenCalledExactlyOnceWith(null);
  });
});

describe("unregisterIpcHandlers", () => {
  it("removes the handler for every implemented channel", () => {
    register();
    unregisterIpcHandlers();
    const removed = mocks.ipcRemoveHandler.mock.calls.map(
      (call) => call[0] as string,
    );
    expect(removed.sort()).toEqual([...IMPLEMENTED_CHANNELS].sort());
  });
});
