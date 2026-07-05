import { ApiError } from "@/services/api-error";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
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

/** The preload API when running inside Electron, otherwise undefined. */
export function getIpcApi(): KhmerDubApi | undefined {
  return window.khmerdub;
}

/**
 * Endpoint path → proxy channel invocation. One channel per action per
 * part 12; extend this map together with the IPC contract when new
 * endpoints gain proxy channels.
 */
const IPC_ROUTES: Readonly<
  Record<string, (api: KhmerDubApi) => Promise<IpcResult<BackendHttpResponse>>>
> = {
  "/health": (api) => api.getHealth(),
  "/system": (api) => api.getSystem(),
};

/**
 * Perform a GET request over IPC and return the raw proxied response.
 * The caller (api-client) validates the envelope and payload with Zod.
 *
 * @throws ApiError when the path has no proxy channel, the request is
 *   cancelled, or the main process reports a transport failure.
 */
export async function ipcGet(
  api: KhmerDubApi,
  path: string,
  signal?: AbortSignal,
): Promise<BackendHttpResponse> {
  const route = IPC_ROUTES[path];
  if (route === undefined) {
    // Client-side code (same category as BACKEND_UNREACHABLE): surfaces
    // a missing contract entry explicitly instead of silently falling
    // back to renderer HTTP, which is not the production path.
    throw new ApiError({
      code: "IPC_CHANNEL_MISSING",
      message: `No IPC channel is registered for GET ${path}.`,
      recoverable: false,
    });
  }

  const result = await abortable(route(api), signal);
  if (!result.ok) {
    throw new ApiError({
      code: result.error.code,
      message: result.error.message,
      recoverable: result.error.recoverable,
    });
  }
  return result.data;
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
