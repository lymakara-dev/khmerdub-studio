/**
 * Project data-plane service tests (handbook part 20, /projects;
 * ADR-0007). Covers both transports — the IPC data proxies used inside
 * Electron and the HTTP fallback for plain-browser development — plus
 * wire-format mapping (snake_case payloads, camelCase results) and error
 * mapping onto structured ApiError codes.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  createProjectRecord,
  deleteProjectRecord,
  getProjectRecord,
  getProjectThumbnail,
  listProjectRecords,
  toUpdatePayload,
  updateProjectRecord,
} from "@/services/project-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireProject = {
  id: "11111111-1111-4111-8111-111111111111",
  name: "Demo",
  root_path: "/media/demo",
  description: "A demo project",
  thumbnail_path: null,
  last_opened_at: "2026-07-06T10:00:00Z",
  created_at: "2026-07-05T09:00:00Z",
  updated_at: "2026-07-06T10:00:00Z",
};

const camelProject = {
  id: wireProject.id,
  name: "Demo",
  rootPath: "/media/demo",
  description: "A demo project",
  thumbnailPath: null,
  lastOpenedAt: "2026-07-06T10:00:00Z",
  createdAt: "2026-07-05T09:00:00Z",
  updatedAt: "2026-07-06T10:00:00Z",
};

const notFoundEnvelope = {
  success: false,
  error: {
    code: "PROJECT_NOT_FOUND",
    message: "The requested project does not exist.",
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

function jsonResponse(
  body: unknown,
  init: { status?: number } = {},
): Response {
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
  it("lists projects through backend:list-projects and maps to camelCase", async () => {
    const api = stubIpcApi({
      listProjectRecords: vi.fn().mockResolvedValue(ipcOk(envelope([wireProject]))),
    });

    const projects = await listProjectRecords();

    expect(projects).toEqual([camelProject]);
    expect(api.listProjectRecords).toHaveBeenCalledOnce();
  });

  it("creates a project through backend:create-project with the wire payload", async () => {
    const api = stubIpcApi({
      createProjectRecord: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireProject), { status: 201 })),
    });

    const project = await createProjectRecord({
      name: "Demo",
      rootPath: "/media/demo",
      description: "A demo project",
    });

    expect(project).toEqual(camelProject);
    expect(api.createProjectRecord).toHaveBeenCalledExactlyOnceWith({
      name: "Demo",
      root_path: "/media/demo",
      description: "A demo project",
    });
  });

  it("omits an unspecified description from the create payload", async () => {
    const api = stubIpcApi({
      createProjectRecord: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireProject), { status: 201 })),
    });

    await createProjectRecord({ name: "Demo", rootPath: "/media/demo" });

    expect(api.createProjectRecord).toHaveBeenCalledExactlyOnceWith({
      name: "Demo",
      root_path: "/media/demo",
    });
  });

  it("fetches a single project through backend:get-project", async () => {
    const api = stubIpcApi({
      getProjectRecord: vi.fn().mockResolvedValue(ipcOk(envelope(wireProject))),
    });

    const project = await getProjectRecord(wireProject.id);

    expect(project).toEqual(camelProject);
    expect(api.getProjectRecord).toHaveBeenCalledExactlyOnceWith(
      wireProject.id,
    );
  });

  it("updates a project through backend:update-project with mapped fields", async () => {
    const api = stubIpcApi({
      updateProjectRecord: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope(wireProject))),
    });

    await updateProjectRecord(wireProject.id, {
      name: "Renamed",
      markOpened: true,
    });

    expect(api.updateProjectRecord).toHaveBeenCalledExactlyOnceWith(
      wireProject.id,
      { name: "Renamed", mark_opened: true },
    );
  });

  it("deletes a project through backend:delete-project and returns null", async () => {
    const api = stubIpcApi({
      deleteProjectRecord: vi.fn().mockResolvedValue(ipcOk(envelope(null))),
    });

    await expect(deleteProjectRecord(wireProject.id)).resolves.toBeNull();
    expect(api.deleteProjectRecord).toHaveBeenCalledExactlyOnceWith(
      wireProject.id,
    );
  });

  it("fetches a thumbnail through backend:get-project-thumbnail and maps to camelCase (ADR-0017)", async () => {
    const api = stubIpcApi({
      getProjectThumbnail: vi.fn().mockResolvedValue(
        ipcOk(
          envelope({ content_base64: "ZmFrZS1qcGVn", mime_type: "image/jpeg" }),
        ),
      ),
    });

    const thumbnail = await getProjectThumbnail(wireProject.id);

    expect(thumbnail).toEqual({
      contentBase64: "ZmFrZS1qcGVn",
      mimeType: "image/jpeg",
    });
    expect(api.getProjectThumbnail).toHaveBeenCalledExactlyOnceWith(
      wireProject.id,
    );
  });

  it("treats a null-content thumbnail payload as success, not an error (ADR-0017)", async () => {
    stubIpcApi({
      getProjectThumbnail: vi
        .fn()
        .mockResolvedValue(
          ipcOk(envelope({ content_base64: null, mime_type: null })),
        ),
    });

    await expect(getProjectThumbnail(wireProject.id)).resolves.toEqual({
      contentBase64: null,
      mimeType: null,
    });
  });

  it("maps PROJECT_NOT_FOUND on the thumbnail endpoint onto ApiError", async () => {
    stubIpcApi({
      getProjectThumbnail: vi
        .fn()
        .mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getProjectThumbnail("missing"));

    expect(error.code).toBe("PROJECT_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubIpcApi({
      getProjectRecord: vi
        .fn()
        .mockResolvedValue(ipcOk(notFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getProjectRecord("missing"));

    expect(error.code).toBe("PROJECT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      listProjectRecords: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([{ id: 42 }]))),
    });

    const error = await captureRejection(listProjectRecords());

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("propagates main-process transport errors as ApiError", async () => {
    stubIpcApi({
      listProjectRecords: vi.fn().mockResolvedValue({
        ok: false,
        error: {
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        },
      }),
    });

    const error = await captureRejection(listProjectRecords());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists projects from GET /api/v1/projects", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireProject]))),
    );

    const projects = await listProjectRecords();

    expect(projects).toEqual([camelProject]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/projects");
    expect(init.method).toBe("GET");
  });

  it("creates a project with a JSON POST body", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireProject), { status: 201 })),
    );

    await createProjectRecord({ name: "Demo", rootPath: "/media/demo" });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://127.0.0.1:8000/api/v1/projects");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({
      Accept: "application/json",
      "Content-Type": "application/json",
    });
    expect(JSON.parse(init.body as string)).toEqual({
      name: "Demo",
      root_path: "/media/demo",
    });
  });

  it("updates a project with a JSON PATCH body, preserving a null description", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireProject))),
    );

    await updateProjectRecord(wireProject.id, { description: null });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/projects/${wireProject.id}`,
    );
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({ description: null });
  });

  it("deletes a project with DELETE and no body", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(null))),
    );

    await expect(deleteProjectRecord(wireProject.id)).resolves.toBeNull();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/projects/${wireProject.id}`,
    );
    expect(init.method).toBe("DELETE");
    expect(init.body).toBeUndefined();
    expect(init.headers).toEqual({ Accept: "application/json" });
  });

  it("fetches a thumbnail from GET /api/v1/projects/{id}/thumbnail (ADR-0017)", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(
        jsonResponse(
          envelope({ content_base64: "ZmFrZS1qcGVn", mime_type: "image/jpeg" }),
        ),
      ),
    );

    const thumbnail = await getProjectThumbnail(wireProject.id);

    expect(thumbnail).toEqual({
      contentBase64: "ZmFrZS1qcGVn",
      mimeType: "image/jpeg",
    });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/projects/${wireProject.id}/thumbnail`,
    );
    expect(init.method).toBe("GET");
  });

  it("maps the backend error envelope onto ApiError", async () => {
    stubFetch(() =>
      Promise.resolve(jsonResponse(notFoundEnvelope, { status: 404 })),
    );

    const error = await captureRejection(deleteProjectRecord("missing"));

    expect(error.code).toBe("PROJECT_NOT_FOUND");
    expect(error.status).toBe(404);
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(listProjectRecords());

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});

describe("toUpdatePayload", () => {
  it("sends only the fields the caller supplied", () => {
    expect(toUpdatePayload({ name: "New" })).toEqual({ name: "New" });
    expect(toUpdatePayload({ markOpened: true })).toEqual({
      mark_opened: true,
    });
  });

  it("distinguishes a cleared description from an absent one", () => {
    expect(toUpdatePayload({ description: null })).toEqual({
      description: null,
    });
    expect(toUpdatePayload({ name: "New" })).not.toHaveProperty("description");
  });
});
