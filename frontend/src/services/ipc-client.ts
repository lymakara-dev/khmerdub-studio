import { ApiError } from "@/services/api-error";

import type {
  BackendHttpResponse,
  IpcResult,
  JobStatusFilter,
  KhmerDubApi,
  ProjectCreatePayload,
  ProjectUpdatePayload,
  ProviderTestPayload,
  SettingsUpdatePayload,
  TranslationUpdatePayload,
  VideoExportPayload,
  VideoImportPayload,
} from "../../electron/ipc/contract";

/**
 * Renderer IPC client (handbook part 06, "IPC Layer"; part 12).
 *
 * Inside Electron the preload script exposes `window.khmerdub`, and all
 * backend data requests must travel Component → Service → IPC Client →
 * Electron Main → Backend (lead ruling in TASKS.md: renderer HTTP is not
 * the production path). This module invokes the proxy channels and maps
 * IPC failures onto {@link ApiError} so consumers see one error surface.
 *
 * Timeout placement: transport timeouts (part 20: health 5s, API 30s)
 * are enforced by the main process, which owns the HTTP socket. This
 * module only honours caller cancellation (e.g. TanStack Query) by
 * detaching from the in-flight invoke — the underlying request cannot
 * be aborted across the IPC boundary, so its eventual result is simply
 * discarded.
 */

/** HTTP methods with backend data-proxy channels (part 20, /projects). */
export type HttpMethod = "GET" | "POST" | "PATCH" | "DELETE";

/** A backend request routed over the IPC data proxies. */
export interface IpcRequest {
  readonly method: HttpMethod;
  /** Versioned-API path, e.g. `/projects/{id}` with the id substituted. */
  readonly path: string;
  /** JSON body for POST/PATCH requests, already in wire format. */
  readonly body?: unknown;
}

/** The preload API when running inside Electron, otherwise undefined. */
export function getIpcApi(): KhmerDubApi | undefined {
  return window.khmerdub;
}

/**
 * Invocation of one proxy channel. `params` holds the values captured by
 * the `:param` segments of the route template; `query` holds the parsed
 * `?key=value` search params (empty when the request path has none);
 * `body` is the wire-format JSON body built by the service layer, so the
 * payload casts below only restate what the typed services already
 * guarantee.
 */
type IpcRouteInvoke = (
  api: KhmerDubApi,
  params: Readonly<Record<string, string>>,
  body: unknown,
  query: URLSearchParams,
) => Promise<IpcResult<BackendHttpResponse>>;

/** Body shape posted to the queue action endpoints (part 20, `/queue/*`). */
interface QueueActionBody {
  readonly job_id: string;
}

/**
 * `"METHOD /path/template"` → proxy channel invocation. One channel per
 * action per part 12; `:param` segments match exactly one path segment.
 * Extend this map together with the IPC contract when new endpoints gain
 * proxy channels.
 */
const IPC_ROUTES: Readonly<Record<string, IpcRouteInvoke>> = {
  "GET /health": (api) => api.getHealth(),
  "GET /system": (api) => api.getSystem(),
  // System metrics data proxy (part 15, Monitoring; ADR-0020 WP-3).
  "GET /system/metrics": (api) => api.getSystemMetrics(),
  // Project data proxies (part 20, /projects; ADR-0007 "…Record" naming).
  "GET /projects": (api) => api.listProjectRecords(),
  "POST /projects": (api, _params, body) =>
    api.createProjectRecord(body as ProjectCreatePayload),
  "GET /projects/:id": (api, params) => api.getProjectRecord(params.id),
  "PATCH /projects/:id": (api, params, body) =>
    api.updateProjectRecord(params.id, body as ProjectUpdatePayload),
  "DELETE /projects/:id": (api, params) => api.deleteProjectRecord(params.id),
  // Project thumbnail data proxy (Phase 17 WP-3; ADR-0017).
  "GET /projects/:id/thumbnail": (api, params) =>
    api.getProjectThumbnail(params.id),
  // Job / queue-status data proxies (part 20, /jobs, /queue/status; WP-4).
  "GET /jobs": (api, _params, _body, query) => {
    const statusFilter = query.get("status");
    return api.listJobRecords(
      statusFilter === null ? undefined : (statusFilter as JobStatusFilter),
    );
  },
  "GET /jobs/:id": (api, params) => api.getJobRecord(params.id),
  "GET /jobs/:id/logs": (api, params) => api.getJobLogs(params.id),
  "GET /jobs/:id/stages": (api, params) => api.getJobStages(params.id),
  "GET /jobs/:id/render-jobs": (api, params) => api.getJobRenderJobs(params.id),
  "GET /queue/status": (api) => api.getQueueStatus(),
  // Queue action proxies (part 20, /queue/*; WP-2's lead-accepted body
  // shape `{"job_id": "<uuid>"}`, WP-4). Every underlying command acts on
  // one job, so the wire body's `job_id` is unwrapped into the dedicated
  // preload argument.
  "POST /queue/start": (api, _params, body) =>
    api.startJob((body as QueueActionBody).job_id),
  "POST /queue/pause": (api, _params, body) =>
    api.pauseJob((body as QueueActionBody).job_id),
  "POST /queue/resume": (api, _params, body) =>
    api.resumeJob((body as QueueActionBody).job_id),
  "POST /queue/cancel": (api, _params, body) =>
    api.cancelJob((body as QueueActionBody).job_id),
  "POST /queue/retry": (api, _params, body) =>
    api.retryJob((body as QueueActionBody).job_id),
  // Video import/library data proxies (part 20, /videos; ADR-0009; WP-4).
  // `video:import-folder` has no REST path of its own (the directory walk
  // is main-process-only) so it is not routed here; video-service.ts
  // calls it directly as a shell command, mirroring project-shell-service.
  "GET /videos": (api, _params, _body, query) =>
    api.listVideos(query.get("project_id") ?? ""),
  "POST /videos/import": (api, _params, body) =>
    api.importVideos(body as VideoImportPayload),
  "GET /videos/:id": (api, params) => api.getVideo(params.id),
  "DELETE /videos/:id": (api, params) => api.deleteVideo(params.id),
  "GET /videos/:id/assets": (api, params) => api.getVideoAssets(params.id),
  // User export data proxy (part 20, /videos/{id}/export; ADR-0018;
  // Phase 18 WP-3).
  "POST /videos/:id/export": (api, params, body) =>
    api.exportVideo(params.id, body as VideoExportPayload),
  // Transcript data proxies (part 20, /transcripts; ADR-0011; WP-4).
  "GET /transcripts": (api, _params, _body, query) =>
    api.listTranscripts(query.get("video_id") ?? ""),
  "GET /transcripts/:id": (api, params) => api.getTranscript(params.id),
  "GET /transcripts/:id/segments": (api, params) =>
    api.getTranscriptSegments(params.id),
  "GET /transcripts/:id/speakers": (api, params) =>
    api.getTranscriptSpeakers(params.id),
  "GET /transcripts/:id/translations": (api, params) =>
    api.getTranscriptTranslations(params.id),
  "GET /transcripts/:id/tts-outputs": (api, params) =>
    api.getTranscriptTtsOutputs(params.id),
  "PATCH /transcripts/translations/:id": (api, params, body) =>
    api.updateTranslation(params.id, body as TranslationUpdatePayload),
  // Settings data proxies (part 20, /settings; ADR-0019; WP-3).
  "GET /settings": (api) => api.getSettings(),
  "PATCH /settings": (api, _params, body) =>
    api.updateSettings(body as SettingsUpdatePayload),
  // Provider data proxies (part 20, /providers; ADR-0019; WP-3).
  "GET /providers": (api) => api.listProviders(),
  "GET /providers/health": (api) => api.getProviderHealth(),
  "POST /providers/test": (api, _params, body) =>
    api.testProvider(body as ProviderTestPayload),
};

/** A route resolved for a concrete request path. */
interface IpcRouteMatch {
  readonly invoke: IpcRouteInvoke;
  readonly params: Readonly<Record<string, string>>;
  readonly query: URLSearchParams;
}

/** Resolve `method path` against the route templates above. */
function matchRoute(method: HttpMethod, path: string): IpcRouteMatch | undefined {
  const [pathname, search] = splitQuery(path);
  const requestSegments = pathname.split("/");
  const query = new URLSearchParams(search);
  for (const [key, invoke] of Object.entries(IPC_ROUTES)) {
    const [routeMethod, template] = key.split(" ");
    if (routeMethod !== method || template === undefined) {
      continue;
    }
    const params = matchTemplate(template.split("/"), requestSegments);
    if (params !== undefined) {
      return { invoke, params, query };
    }
  }
  return undefined;
}

/** Split a request path into its pathname and `?query` string (if any). */
function splitQuery(path: string): readonly [string, string] {
  const separatorIndex = path.indexOf("?");
  return separatorIndex === -1
    ? [path, ""]
    : [path.slice(0, separatorIndex), path.slice(separatorIndex + 1)];
}

/** Match path segments against template segments, capturing `:param`s. */
function matchTemplate(
  templateSegments: readonly string[],
  requestSegments: readonly string[],
): Record<string, string> | undefined {
  if (templateSegments.length !== requestSegments.length) {
    return undefined;
  }
  const params: Record<string, string> = {};
  for (const [index, templateSegment] of templateSegments.entries()) {
    const requestSegment = requestSegments[index];
    if (templateSegment.startsWith(":")) {
      if (requestSegment === "") {
        return undefined;
      }
      params[templateSegment.slice(1)] = requestSegment;
    } else if (templateSegment !== requestSegment) {
      return undefined;
    }
  }
  return params;
}

/**
 * Unwrap an {@link IpcResult}, mapping the structured IpcError of a
 * failed invocation onto {@link ApiError}. Shared by the data-proxy
 * routing below and the project shell-command service.
 */
export function unwrapIpcResult<T>(result: IpcResult<T>): T {
  if (!result.ok) {
    throw new ApiError({
      code: result.error.code,
      message: result.error.message,
      recoverable: result.error.recoverable,
    });
  }
  return result.data;
}

/**
 * Perform a backend request over IPC and return the raw proxied response.
 * The caller (api-client) validates the envelope and payload with Zod.
 *
 * @throws ApiError when the path has no proxy channel, the request is
 *   cancelled, or the main process reports a transport failure.
 */
export async function ipcRequest(
  api: KhmerDubApi,
  request: IpcRequest,
  signal?: AbortSignal,
): Promise<BackendHttpResponse> {
  const route = matchRoute(request.method, request.path);
  if (route === undefined) {
    // Client-side code (same category as BACKEND_UNREACHABLE): surfaces
    // a missing contract entry explicitly instead of silently falling
    // back to renderer HTTP, which is not the production path.
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: `No IPC channel is registered for ${request.method} ${request.path}.`,
      recoverable: false,
    });
  }

  const result = await abortable(
    route.invoke(api, route.params, request.body, route.query),
    signal,
  );
  return unwrapIpcResult(result);
}

/**
 * Perform a GET request over IPC. Convenience wrapper around
 * {@link ipcRequest} kept for the read-only endpoints.
 */
export function ipcGet(
  api: KhmerDubApi,
  path: string,
  signal?: AbortSignal,
): Promise<BackendHttpResponse> {
  return ipcRequest(api, { method: "GET", path }, signal);
}

/** Reject with REQUEST_ABORTED as soon as `signal` aborts. */
function abortable<T>(promise: Promise<T>, signal?: AbortSignal): Promise<T> {
  if (signal === undefined) {
    return promise;
  }
  if (signal.aborted) {
    return Promise.reject(abortedError());
  }
  return new Promise<T>((resolve, reject) => {
    const onAbort = (): void => {
      reject(abortedError());
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise
      .then((value) => {
        resolve(value);
      })
      .catch((cause: unknown) => {
        reject(cause instanceof Error ? cause : new Error(String(cause)));
      })
      .finally(() => {
        signal.removeEventListener("abort", onAbort);
      });
  });
}

function abortedError(): ApiError {
  return new ApiError({
    code: "REQUEST_ABORTED",
    message: "The request was cancelled.",
    recoverable: true,
  });
}
