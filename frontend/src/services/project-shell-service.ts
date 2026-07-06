import { unwrapBackendEnvelope } from "@/services/api-client";
import { ApiError } from "@/services/api-error";
import { getIpcApi, unwrapIpcResult } from "@/services/ipc-client";
import {
  createProjectRecord,
  toCreatePayload,
  updateProjectRecord,
} from "@/services/project-service";
import {
  projectSchema,
  type Project,
  type ProjectCreateInput,
  type ProjectSaveInput,
} from "@/types/project";

import type {
  BackendHttpResponse,
  IpcResult,
} from "../../electron/ipc/contract";

/**
 * Service wrappers for the `project:*` shell commands (handbook part 20;
 * ADR-0007 semantics). Inside Electron these commands run in the main
 * process, which owns the shell's active-project state and the window
 * title: `project:open` sets recency and the title, `project:save`
 * refreshes the active snapshot on rename, `project:close` clears both.
 *
 * In a plain browser (no preload API) the wrappers fall back to the
 * project data plane so the backend effect is identical; the shell-only
 * side effects (window title, main-process active-project state) simply
 * do not exist there. The renderer's own active-project state lives in
 * the Zustand store either way.
 *
 * Responses are validated with Zod here, in the renderer, exactly like
 * the data-plane services (lead ruling: the main process forwards the
 * part 20 envelope unvalidated).
 */

/** Create a project via `project:create` (never opens it — ADR-0007). */
export function createProject(input: ProjectCreateInput): Promise<Project> {
  const api = getIpcApi();
  if (api === undefined) {
    return createProjectRecord(input);
  }
  return invokeShellCommand("project:create", () =>
    api.createProject(toCreatePayload(input)),
  );
}

/**
 * Open a project via `project:open`: the backend stamps recency and the
 * shell records the project as active and updates the window title.
 */
export function openProject(projectId: string): Promise<Project> {
  const api = getIpcApi();
  if (api === undefined) {
    return updateProjectRecord(projectId, { markOpened: true });
  }
  return invokeShellCommand("project:open", () => api.openProject(projectId));
}

/**
 * Flush pending edits via `project:save` (ADR-0007: an explicit PATCH
 * flush, never a file write and never a recency change).
 */
export function saveProject(
  projectId: string,
  edits: ProjectSaveInput,
): Promise<Project> {
  const api = getIpcApi();
  if (api === undefined) {
    return updateProjectRecord(projectId, edits);
  }
  return invokeShellCommand("project:save", () =>
    api.saveProject(projectId, toSavePayload(edits)),
  );
}

/**
 * Clear the shell's active project via `project:close`. No backend call
 * is made (ADR-0007); outside Electron there is no shell state to clear,
 * so the fallback resolves immediately.
 */
export async function closeProject(): Promise<null> {
  const api = getIpcApi();
  if (api === undefined) {
    return null;
  }
  const startedAt = performance.now();
  try {
    unwrapIpcResult(await api.closeProject());
  } catch (cause) {
    throw logAndReturn("project:close", startedAt, toShellError(cause));
  }
  logCommand("project:close", startedAt);
  return null;
}

/** Map camelCase save edits onto the snake_case-compatible wire payload. */
function toSavePayload(edits: ProjectSaveInput): ProjectSaveInput {
  return {
    ...(edits.name !== undefined ? { name: edits.name } : {}),
    ...("description" in edits ? { description: edits.description } : {}),
  };
}

/**
 * Invoke a shell command that returns the raw part 20 envelope, unwrap
 * it, and validate the project payload.
 */
async function invokeShellCommand(
  command: string,
  invoke: () => Promise<IpcResult<BackendHttpResponse>>,
): Promise<Project> {
  const startedAt = performance.now();
  let project: Project;
  try {
    const response = unwrapIpcResult(await invoke());
    project = unwrapBackendEnvelope(response, projectSchema);
  } catch (cause) {
    throw logAndReturn(command, startedAt, toShellError(cause));
  }
  logCommand(command, startedAt);
  return project;
}

/** Preserve structured errors; wrap anything else (never swallow). */
function toShellError(cause: unknown): ApiError {
  if (cause instanceof ApiError) {
    return cause;
  }
  return new ApiError(
    {
      code: "IPC_COMMAND_FAILED",
      message: "The shell command failed unexpectedly.",
      recoverable: false,
    },
    { cause },
  );
}

/** Log command and duration per part 20 ("Logging"); ids are never paths. */
function logCommand(command: string, startedAt: number): void {
  const durationMs = Math.round(performance.now() - startedAt);
  console.debug(`${command} succeeded (${durationMs}ms)`);
}

/** Log a failed command and return the error for throwing at the call site. */
function logAndReturn(
  command: string,
  startedAt: number,
  error: ApiError,
): ApiError {
  const durationMs = Math.round(performance.now() - startedAt);
  console.error(`${command} failed after ${durationMs}ms`, {
    code: error.code,
    status: error.status,
    requestId: error.requestId,
    recoverable: error.recoverable,
  });
  return error;
}
