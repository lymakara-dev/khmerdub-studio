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
}));

vi.mock("electron", () => ({
  contextBridge: { exposeInMainWorld: mocks.exposeInMainWorld },
  ipcRenderer: {
    invoke: mocks.invoke,
    on: mocks.on,
    removeListener: mocks.removeListener,
  },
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
        "showOpenProjectDialog",
        "showSaveProjectDialog",
        "showImportVideosDialog",
        "showExportFolderDialog",
        "onBackendConnected",
        "onBackendDisconnected",
      ].sort(),
    );
    for (const value of Object.values(api)) {
      expect(typeof value).toBe("function");
    }
  });
});

describe("request methods invoke their contract channels", () => {
  const cases: readonly (readonly [string, () => Promise<unknown>])[] = [
    [IPC_CHANNELS.backendGetStatus, () => api.getBackendStatus()],
    [IPC_CHANNELS.backendGetHealth, () => api.getHealth()],
    [IPC_CHANNELS.backendGetSystem, () => api.getSystem()],
    [IPC_CHANNELS.dialogOpenProject, () => api.showOpenProjectDialog()],
    [IPC_CHANNELS.dialogSaveProject, () => api.showSaveProjectDialog()],
    [IPC_CHANNELS.dialogImportVideos, () => api.showImportVideosDialog()],
    [
      IPC_CHANNELS.dialogSelectExportFolder,
      () => api.showExportFolderDialog(),
    ],
  ];

  it.each(cases)("%s", async (channel, callMethod) => {
    mocks.invoke.mockClear();
    const envelope = { ok: true, data: { cancelled: true } };
    mocks.invoke.mockResolvedValue(envelope);

    const result = await callMethod();

    expect(mocks.invoke).toHaveBeenCalledExactlyOnceWith(channel);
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
