/**
 * Renderer IPC client tests (handbook part 06, IPC Layer; part 12,
 * Testing). Covers transport detection (`getIpcApi`), the path → proxy
 * channel routing, the IPC_CHANNEL_MISSING guard against silent HTTP
 * fallback, mapping of structured IpcError results onto ApiError, and
 * caller cancellation (REQUEST_ABORTED).
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import { getIpcApi, ipcGet } from "@/services/ipc-client";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

function okResult(
  payload: unknown = { success: true, data: {}, meta: {} },
): IpcResult<BackendHttpResponse> {
  return { ok: true, data: { status: 200, requestId: "req-1", payload } };
}

function createApi(overrides: Partial<KhmerDubApi> = {}): KhmerDubApi {
  return {
    getBackendStatus: vi.fn(),
    getHealth: vi.fn().mockResolvedValue(okResult()),
    getSystem: vi.fn().mockResolvedValue(okResult()),
    listProjectRecords: vi.fn().mockResolvedValue(okResult()),
    createProjectRecord: vi.fn().mockResolvedValue(okResult()),
    getProjectRecord: vi.fn().mockResolvedValue(okResult()),
    updateProjectRecord: vi.fn().mockResolvedValue(okResult()),
    deleteProjectRecord: vi.fn().mockResolvedValue(okResult()),
    createProject: vi.fn().mockResolvedValue(okResult()),
    openProject: vi.fn().mockResolvedValue(okResult()),
    saveProject: vi.fn().mockResolvedValue(okResult()),
    closeProject: vi.fn(),
    showOpenProjectDialog: vi.fn(),
    showSaveProjectDialog: vi.fn(),
    showImportVideosDialog: vi.fn(),
    showExportFolderDialog: vi.fn(),
    onBackendConnected: vi.fn(),
    onBackendDisconnected: vi.fn(),
    ...overrides,
  };
}

/** Resolve with the rejection reason of `promise` (which must reject). */
async function captureRejection(promise: Promise<unknown>): Promise<ApiError> {
  const outcome = await promise.then(
    () => undefined,
    (cause: unknown) => cause,
  );
  expect(outcome).toBeInstanceOf(ApiError);
  return outcome as ApiError;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("getIpcApi", () => {
  it("returns undefined outside Electron (no preload API)", () => {
    expect(getIpcApi()).toBeUndefined();
  });

  it("returns the preload API when window.khmerdub is exposed", () => {
    const api = createApi();
    vi.stubGlobal("khmerdub", api);
    expect(getIpcApi()).toBe(api);
  });
});

describe("ipcGet routing", () => {
  it("routes GET /health to the backend:get-health proxy", async () => {
    const api = createApi();
    const response = await ipcGet(api, "/health");

    expect(api.getHealth).toHaveBeenCalledOnce();
    expect(api.getSystem).not.toHaveBeenCalled();
    expect(response.status).toBe(200);
    expect(response.requestId).toBe("req-1");
  });

  it("routes GET /system to the backend:get-system proxy", async () => {
    const api = createApi();
    await ipcGet(api, "/system");

    expect(api.getSystem).toHaveBeenCalledOnce();
    expect(api.getHealth).not.toHaveBeenCalled();
  });

  it("returns the raw proxied response untouched", async () => {
    const payload = { success: true, data: { status: "ok" }, meta: {} };
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue(okResult(payload)),
    });

    const response = await ipcGet(api, "/health");

    expect(response).toEqual({ status: 200, requestId: "req-1", payload });
  });

  it("fails loudly with IPC_CHANNEL_MISSING for a path without a proxy channel", async () => {
    const api = createApi();

    const error = await captureRejection(ipcGet(api, "/projects"));

    expect(error.code).toBe("IPC_CHANNEL_MISSING");
    expect(error.recoverable).toBe(false);
    expect(api.getHealth).not.toHaveBeenCalled();
    expect(api.getSystem).not.toHaveBeenCalled();
  });
});

describe("ipcGet error mapping", () => {
  it("maps a structured IpcError result onto ApiError", async () => {
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/health"));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.message).toBe("The backend could not be reached.");
    expect(error.recoverable).toBe(true);
  });

  it("preserves main-process timeout errors (REQUEST_TIMEOUT)", async () => {
    const api = createApi({
      getSystem: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "REQUEST_TIMEOUT",
          message: "The backend did not respond in time.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/system"));

    expect(error.code).toBe("REQUEST_TIMEOUT");
    expect(error.recoverable).toBe(true);
  });

  it("preserves sender-rejection errors (IPC_SENDER_REJECTED)", async () => {
    const api = createApi({
      getHealth: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "IPC_SENDER_REJECTED",
          message: "The request came from an untrusted sender.",
          recoverable: false,
        },
      }),
    });

    const error = await captureRejection(ipcGet(api, "/health"));

    expect(error.code).toBe("IPC_SENDER_REJECTED");
    expect(error.recoverable).toBe(false);
  });
});

describe("ipcGet cancellation", () => {
  it("rejects with REQUEST_ABORTED when the signal is already aborted", async () => {
    const api = createApi();
    const controller = new AbortController();
    controller.abort();

    const error = await captureRejection(
      ipcGet(api, "/health", controller.signal),
    );

    expect(error.code).toBe("REQUEST_ABORTED");
    expect(error.recoverable).toBe(true);
  });

  it("rejects with REQUEST_ABORTED when aborted while in flight", async () => {
    const api = createApi({
      getHealth: vi.fn().mockReturnValue(new Promise(() => undefined)),
    });
    const controller = new AbortController();

    const pending = ipcGet(api, "/health", controller.signal);
    controller.abort();

    const error = await captureRejection(pending);
    expect(error.code).toBe("REQUEST_ABORTED");
  });
});
