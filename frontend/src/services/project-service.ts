import { z } from "zod";

import { apiDelete, apiGet, apiPatch, apiPost } from "@/services/api-client";
import {
  projectListSchema,
  projectSchema,
  projectThumbnailSchema,
  type Project,
  type ProjectCreateInput,
  type ProjectThumbnail,
  type ProjectUpdateInput,
} from "@/types/project";

import type {
  ProjectCreatePayload,
  ProjectUpdatePayload,
} from "../../electron/ipc/contract";

/**
 * Service functions for the project data plane (`/api/v1/projects`,
 * handbook part 20). Function names mirror the `…ProjectRecord` preload
 * proxies (ADR-0007: projects are database records); the `project:*`
 * shell commands with open/save/close semantics live in
 * `project-shell-service.ts`.
 */

/** DELETE returns `data: null` per part 20. */
const nullDataSchema = z.null();

/**
 * List every project, most recently opened first (ADR-0007: this is also
 * the recent projects list).
 */
export function listProjectRecords(signal?: AbortSignal): Promise<Project[]> {
  return apiGet("/projects", projectListSchema, { signal });
}

/** Create a project record from a name and absolute root directory. */
export function createProjectRecord(
  input: ProjectCreateInput,
  signal?: AbortSignal,
): Promise<Project> {
  return apiPost("/projects", toCreatePayload(input), projectSchema, {
    signal,
  });
}

/** Fetch a single project record. */
export function getProjectRecord(
  projectId: string,
  signal?: AbortSignal,
): Promise<Project> {
  return apiGet(`/projects/${projectId}`, projectSchema, { signal });
}

/**
 * Partially update a project record. `description: null` clears the
 * description; `markOpened: true` asks the backend to stamp
 * `last_opened_at` with its own clock (ADR-0007 recency trigger).
 */
export function updateProjectRecord(
  projectId: string,
  updates: ProjectUpdateInput,
  signal?: AbortSignal,
): Promise<Project> {
  return apiPatch(
    `/projects/${projectId}`,
    toUpdatePayload(updates),
    projectSchema,
    { signal },
  );
}

/**
 * Fetch a project's thumbnail content (Phase 17 WP-3; ADR-0017 via
 * ADR-0010's base64 convention). Null `contentBase64`/`mimeType` is a
 * valid success state — the project has no thumbnail yet, or its stored
 * path is unreadable on disk (ADR-0010's harmless-leak posture). Throws
 * `PROJECT_NOT_FOUND` for an unknown project id.
 */
export function getProjectThumbnail(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectThumbnail> {
  return apiGet(`/projects/${projectId}/thumbnail`, projectThumbnailSchema, {
    signal,
  });
}

/** Delete a project record and every dependent row. */
export function deleteProjectRecord(
  projectId: string,
  signal?: AbortSignal,
): Promise<null> {
  return apiDelete(`/projects/${projectId}`, nullDataSchema, { signal });
}

/** Map the camelCase create input onto the snake_case wire payload. */
export function toCreatePayload(
  input: ProjectCreateInput,
): ProjectCreatePayload {
  return {
    name: input.name,
    root_path: input.rootPath,
    ...(input.description !== undefined
      ? { description: input.description }
      : {}),
  };
}

/**
 * Map the camelCase update input onto the snake_case wire payload. Only
 * fields the caller supplied are sent, because the backend rejects
 * unknown fields (`extra="forbid"`) and treats an explicit
 * `description: null` as a clear.
 */
export function toUpdatePayload(
  updates: ProjectUpdateInput,
): ProjectUpdatePayload {
  return {
    ...(updates.name !== undefined ? { name: updates.name } : {}),
    ...("description" in updates ? { description: updates.description } : {}),
    ...(updates.markOpened !== undefined
      ? { mark_opened: updates.markOpened }
      : {}),
  };
}
