/**
 * Project shell-command service tests (`project:*`, handbook part 20;
 * ADR-0007 semantics). Covers the Electron path (preload API present:
 * shell commands invoked, envelope validated in the renderer, errors
 * mapped onto ApiError) and the plain-browser fallback (data-plane PATCH
 * for open/save, POST for create, no-op close).
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  closeProject,
  createProject,
  openProject,
  saveProject,
} from "@/services/project-shell-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireProject = {
  id: "22222222-2222-4222-8222-222222222222",
  name: "Demo",
  root_path: "/media/demo",
  description: null,
  thumbnail_path: null,
  last_opened_at: "2026-07-06T10:00:00Z",
  created_at: "2026-07-05T09:00:00Z",
  updated_at: "2026-07-06T10:00:00Z",
};

const camelProject = {
  id: wireProject.id,
  name: "Demo",
  rootPath: "/media/demo",
  description: null,
  thumbnailPath: null,
  lastOpenedAt: "2026-07-06T10:00:00Z",
  createdAt: "2026-07-05T09:00:00Z",
  updatedAt: "2026-07-06T10:00:00Z",
};

function ipcOk(
  payload: unknown,
  init: { status?: number } = {},
): IpcResult<BackendHttpResponse> {
  return {
    ok: true,
    data: { status: init.status ?? 200, requestId: "req-shell", payload },
  };
}

function envelope(data: unknown): unknown {
  return { success: true, data, meta: {} };
}

function stubIpcApi(overrides: Partial<KhmerDubApi>): Partial<KhmerDubApi> {
  vi.stubGlobal("khmerdub", overrides);
  return overrides;
}

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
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

describe("inside Electron (preload API present)", () => {
  it("createProject invokes project:create with the wire payload", async () => {
    const api = stubIpcApi({
      createProject: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireProject), { status: 201 })),
    });

    const project = await createProject({
      name: "Demo",
      rootPath: "/media/demo",
    });

    expect(project).toEqual(camelProject);
    expect(api.createProject).toHaveBeenCalledExactlyOnceWith({
      name: "Demo",
      root_path: "/media/demo",
    });
  });

  it("openProject invokes project:open and returns the validated project", async () => {
    const api = stubIpcApi({
      openProject: vi.fn().mockResolvedValue(ipcOk(envelope(wireProject))),
    });

    const project = await openProject(wireProject.id);

    expect(project).toEqual(camelProject);
    expect(api.openProject).toHaveBeenCalledExactlyOnceWith(wireProject.id);
  });

  it("saveProject invokes project:save with only the supplied edits", async () => {
    const api = stubIpcApi({
      saveProject: vi.fn().mockResolvedValue(ipcOk(envelope(wireProject))),
    });

    await saveProject(wireProject.id, { name: "Renamed" });

    expect(api.saveProject).toHaveBeenCalledExactlyOnceWith(wireProject.id, {
      name: "Renamed",
    });
  });

  it("closeProject invokes project:close and resolves null", async () => {
    const api = stubIpcApi({
      closeProject: vi.fn().mockResolvedValue({ ok: true, data: null }),
    });

    await expect(closeProject()).resolves.toBeNull();
    expect(api.closeProject).toHaveBeenCalledOnce();
  });

  it("maps a structured IpcError result onto ApiError", async () => {
    stubIpcApi({
      openProject: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "PROJECT_NOT_FOUND",
          message: "The requested project does not exist.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(openProject("missing"));

    expect(error.code).toBe("PROJECT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubIpcApi({
      saveProject: vi.fn().mockResolvedValue(
        ipcOk(
          {
            success: false,
            error: {
              code: "PROJECT_NOT_FOUND",
              message: "The requested project does not exist.",
              recoverable: true,
            },
          },
          { status: 404 },
        ),
      ),
    });

    const error = await captureRejection(
      saveProject("missing", { name: "x" }),
    );

    expect(error.code).toBe("PROJECT_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("rejects a malformed 2xx envelope with INVALID_RESPONSE", async () => {
    stubIpcApi({
      openProject: vi
        .fn()
        .mockResolvedValue(ipcOk({ unexpected: true })),
    });

    const error = await captureRejection(openProject(wireProject.id));

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("wraps unexpected invocation failures in IPC_COMMAND_FAILED", async () => {
    stubIpcApi({
      closeProject: vi.fn().mockRejectedValue(new Error("ipc torn down")),
    });

    const error = await captureRejection(closeProject());

    expect(error.code).toBe("IPC_COMMAND_FAILED");
    expect(error.recoverable).toBe(false);
  });
});

describe("plain-browser fallback (no preload API)", () => {
  it("openProject falls back to PATCH with the mark_opened recency trigger", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireProject))),
    );

    const project = await openProject(wireProject.id);

    expect(project).toEqual(camelProject);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/projects/${wireProject.id}`,
    );
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({ mark_opened: true });
  });

  it("saveProject falls back to PATCH without the recency trigger", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireProject))),
    );

    await saveProject(wireProject.id, { name: "Renamed" });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({ name: "Renamed" });
  });

  it("createProject falls back to POST /projects", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireProject))),
    );

    await createProject({ name: "Demo", rootPath: "/media/demo" });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/projects");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      name: "Demo",
      root_path: "/media/demo",
    });
  });

  it("closeProject resolves null without any backend call", async () => {
    const fetchMock = stubFetch(() => {
      throw new Error("close must not call the backend");
    });

    await expect(closeProject()).resolves.toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
