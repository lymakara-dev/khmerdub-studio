/**
 * Settings data-plane service tests (handbook part 20, /settings;
 * ADR-0019). Covers both transports — the IPC data proxy used inside
 * Electron and the HTTP fallback for plain-browser development — plus
 * wire-format mapping (snake_case `requires_restart` -> camelCase
 * `requiresRestart`) and error mapping onto structured ApiError codes.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import { getSettings, updateSettings } from "@/services/settings-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireSetting = {
  key: "queue_max_retries",
  value: 3,
  source: "default",
  type: "int",
  requires_restart: true,
};

const camelSetting = {
  key: "queue_max_retries",
  value: 3,
  source: "default",
  type: "int",
  requiresRestart: true,
};

const wireThemeSetting = {
  key: "ui_theme",
  value: "system",
  source: "default",
  type: "str",
  requires_restart: false,
};

const camelThemeSetting = {
  key: "ui_theme",
  value: "system",
  source: "default",
  type: "str",
  requiresRestart: false,
};

const unknownKeyEnvelope = {
  success: false,
  error: {
    code: "UNKNOWN_SETTING_KEY",
    message: "Unknown setting key: bogus_key.",
    recoverable: true,
  },
};

function envelope(data: unknown): unknown {
  return { success: true, data, meta: {} };
}

function ipcOk(
  payload: unknown,
  init: { status?: number; requestId?: string } = {},
): IpcResult<BackendHttpResponse> {
  return {
    ok: true,
    data: {
      status: init.status ?? 200,
      requestId: init.requestId ?? "req-ipc",
      payload,
    },
  };
}

function stubIpcApi(overrides: Partial<KhmerDubApi>): Partial<KhmerDubApi> {
  vi.stubGlobal("khmerdub", overrides);
  return overrides;
}

function jsonResponse(body: unknown, init: { status?: number } = {}): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: new Headers({ "Content-Type": "application/json" }),
  });
}

function stubFetch(implementation: typeof fetch): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(implementation);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function captureRejection(promise: Promise<unknown>): Promise<ApiError> {
  const outcome = await promise.then(
    () => undefined,
    (cause: unknown) => cause,
  );
  expect(outcome).toBeInstanceOf(ApiError);
  return outcome as ApiError;
}

beforeEach(() => {
  vi.spyOn(console, "debug").mockImplementation(() => undefined);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("IPC transport (preload API present)", () => {
  it("lists settings through settings:get and maps to camelCase", async () => {
    const api = stubIpcApi({
      getSettings: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireSetting, wireThemeSetting]))),
    });

    const settings = await getSettings();

    expect(settings).toEqual([camelSetting, camelThemeSetting]);
    expect(api.getSettings).toHaveBeenCalledOnce();
  });

  it("updates settings through settings:update with the raw patch", async () => {
    const api = stubIpcApi({
      updateSettings: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireSetting]))),
    });

    const patch = { queue_max_retries: 5, ui_theme: null };
    const settings = await updateSettings(patch);

    expect(settings).toEqual([camelSetting]);
    expect(api.updateSettings).toHaveBeenCalledExactlyOnceWith(patch);
  });

  it("maps a 422 UNKNOWN_SETTING_KEY envelope onto ApiError", async () => {
    stubIpcApi({
      updateSettings: vi
        .fn()
        .mockResolvedValue(ipcOk(unknownKeyEnvelope, { status: 422 })),
    });

    const error = await captureRejection(updateSettings({ bogus_key: 1 }));

    expect(error.code).toBe("UNKNOWN_SETTING_KEY");
    expect(error.status).toBe(422);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      getSettings: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([{ ...wireSetting, source: "bogus" }]))),
    });

    const error = await captureRejection(getSettings());

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists settings from GET /api/v1/settings", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireSetting]))),
    );

    const settings = await getSettings();

    expect(settings).toEqual([camelSetting]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/settings");
    expect(init.method).toBe("GET");
  });

  it("patches settings with a JSON body via PATCH /api/v1/settings", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireSetting]))),
    );

    await updateSettings({ queue_max_retries: 5, whisper_model: null });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/settings");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({
      queue_max_retries: 5,
      whisper_model: null,
    });
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse(unknownKeyEnvelope, { status: 422 })),
    );

    const error = await captureRejection(updateSettings({ bogus_key: 1 }));

    expect(error.code).toBe("UNKNOWN_SETTING_KEY");
    expect(error.status).toBe(422);
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(getSettings());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
