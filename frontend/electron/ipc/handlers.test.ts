/**
 * Main-process IPC handler tests (handbook part 12, Testing: "Main
 * process tests"; Security: "validate IPC sender").
 *
 * Covers, for every registered channel:
 * - registration under the shared contract name,
 * - sender validation (non-main frames and untrusted origins are
 *   rejected with IPC_SENDER_REJECTED before any work happens),
 * - payload rejection on the zero-argument dialog channels
 *   (IPC_INVALID_PAYLOAD),
 * - the part 20 timeouts forwarded to the backend client
 *   (health 5s, API 30s).
 *
 * The `electron` module and the collaborators owned by other suites
 * (backend-client, dialogs) are mocked; sender-validation logic runs
 * for real via window-manager's allow-list.
 */

import type { IpcMainInvokeEvent } from "electron";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { BackendManager } from "../backend-manager";
import type { ShellConfig } from "../config";
import {
  IPC_CHANNELS,
  type BackendStatus,
  type IpcResult,
} from "./contract";
import { registerIpcHandlers, unregisterIpcHandlers } from "./handlers";

const mocks = vi.hoisted(() => ({
  ipcHandle: vi.fn(),
  ipcRemoveHandler: vi.fn(),
  getFocusedWindow: vi.fn((): unknown => null),
  clientGet: vi.fn(),
  showOpenProjectDialog: vi.fn(),
  showSaveProjectDialog: vi.fn(),
  showImportVideosDialog: vi.fn(),
  showExportFolderDialog: vi.fn(),
}));

vi.mock("electron", () => ({
  app: {},
  shell: {},
  dialog: {},
  ipcMain: { handle: mocks.ipcHandle, removeHandler: mocks.ipcRemoveHandler },
  BrowserWindow: { getFocusedWindow: mocks.getFocusedWindow },
}));

vi.mock("../backend-client", () => ({
  BackendHttpClient: class {
    get = mocks.clientGet;
  },
}));

vi.mock("../dialogs", () => ({
  showOpenProjectDialog: mocks.showOpenProjectDialog,
  showSaveProjectDialog: mocks.showSaveProjectDialog,
  showImportVideosDialog: mocks.showImportVideosDialog,
  showExportFolderDialog: mocks.showExportFolderDialog,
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
      spawn: { command: "uv", args: [], cwd: "/opt/khmerdub" },
      healthRequestTimeoutMs: HEALTH_TIMEOUT_MS,
      apiRequestTimeoutMs: API_TIMEOUT_MS,
      healthPollIntervalMs: 500,
      startupTimeoutMs: 30_000,
      shutdownTimeoutMs: 5_000,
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
  IPC_CHANNELS.dialogOpenProject,
  IPC_CHANNELS.dialogSaveProject,
  IPC_CHANNELS.dialogImportVideos,
  IPC_CHANNELS.dialogSelectExportFolder,
] as const;

const DIALOG_CHANNEL_MOCKS = [
  [IPC_CHANNELS.dialogOpenProject, mocks.showOpenProjectDialog],
  [IPC_CHANNELS.dialogSaveProject, mocks.showSaveProjectDialog],
  [IPC_CHANNELS.dialogImportVideos, mocks.showImportVideosDialog],
  [IPC_CHANNELS.dialogSelectExportFolder, mocks.showExportFolderDialog],
] as const;

beforeEach(() => {
  mocks.getFocusedWindow.mockReturnValue(null);
  mocks.clientGet.mockResolvedValue({
    ok: true,
    data: { status: 200, payload: {} },
  });
  for (const [, dialogMock] of DIALOG_CHANNEL_MOCKS) {
    dialogMock.mockResolvedValue({ ok: true, data: { cancelled: true } });
  }
});

afterEach(() => {
  vi.clearAllMocks();
});

describe("registerIpcHandlers", () => {
  it("registers a handler for every implemented contract channel", () => {
    registerIpcHandlers(createConfig(), backendManager);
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
      registerIpcHandlers(createConfig(), backendManager);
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
      registerIpcHandlers(createConfig(), backendManager);
      const result = await invoke(channel, untrustedOriginEvent());
      expect(result).toMatchObject({
        ok: false,
        error: { code: "IPC_SENDER_REJECTED" },
      });
    },
  );

  it("does no backend or dialog work for rejected senders", async () => {
    registerIpcHandlers(createConfig(), backendManager);
    await invoke(IPC_CHANNELS.backendGetHealth, untrustedOriginEvent());
    await invoke(IPC_CHANNELS.backendGetSystem, subFrameEvent());
    for (const [channel] of DIALOG_CHANNEL_MOCKS) {
      await invoke(channel, untrustedOriginEvent());
    }
    expect(mocks.clientGet).not.toHaveBeenCalled();
    for (const [, dialogMock] of DIALOG_CHANNEL_MOCKS) {
      expect(dialogMock).not.toHaveBeenCalled();
    }
  });

  it("trusts only the packaged renderer file URL in production", async () => {
    registerIpcHandlers(createConfig({ isDev: false }), backendManager);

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
    registerIpcHandlers(createConfig(), backendManager);
    const result = await invoke(IPC_CHANNELS.backendGetStatus, trustedEvent());
    expect(result).toEqual({ ok: true, data: backendStatus });
  });

  it("backend:get-health proxies /health with the part 20 health timeout (5s)", async () => {
    registerIpcHandlers(createConfig(), backendManager);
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
    registerIpcHandlers(createConfig(), backendManager);
    const result = await invoke(IPC_CHANNELS.backendGetSystem, trustedEvent());

    expect(mocks.clientGet).toHaveBeenCalledExactlyOnceWith(
      "/system",
      API_TIMEOUT_MS,
    );
    expect(result).toMatchObject({ ok: true });
  });

  it("forwards structured transport errors from the backend client untouched", async () => {
    registerIpcHandlers(createConfig(), backendManager);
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

describe("dialog channels", () => {
  it.each([...DIALOG_CHANNEL_MOCKS])(
    "%s forwards the focused window to the dialog module",
    async (channel, dialogMock) => {
      const focusedWindow = { id: 1 };
      mocks.getFocusedWindow.mockReturnValue(focusedWindow);
      registerIpcHandlers(createConfig(), backendManager);

      const result = await invoke(channel, trustedEvent());

      expect(dialogMock).toHaveBeenCalledExactlyOnceWith(focusedWindow);
      expect(result).toEqual({ ok: true, data: { cancelled: true } });
    },
  );

  it.each([...DIALOG_CHANNEL_MOCKS])(
    "%s rejects unexpected payloads with IPC_INVALID_PAYLOAD",
    async (channel, dialogMock) => {
      registerIpcHandlers(createConfig(), backendManager);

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
    registerIpcHandlers(createConfig(), backendManager);
    await invoke(IPC_CHANNELS.dialogOpenProject, trustedEvent());
    expect(mocks.showOpenProjectDialog).toHaveBeenCalledExactlyOnceWith(null);
  });
});

describe("unregisterIpcHandlers", () => {
  it("removes the handler for every implemented channel", () => {
    registerIpcHandlers(createConfig(), backendManager);
    unregisterIpcHandlers();
    const removed = mocks.ipcRemoveHandler.mock.calls.map(
      (call) => call[0] as string,
    );
    expect(removed.sort()).toEqual([...IMPLEMENTED_CHANNELS].sort());
  });
});
