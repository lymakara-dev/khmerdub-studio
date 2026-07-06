/**
 * Payload validation for the project IPC channels (part 12, Payload
 * Validation: "Validate every payload"; part 20, Validation: required
 * fields, types, file paths, UUIDs).
 *
 * Pure functions with no Electron dependency, mirroring the sanitization
 * style of `../dialogs`. Every rejection carries a machine-readable
 * kebab-case reason; reasons never include the offending values —
 * project names and paths are user data (part 15).
 *
 * Validated payloads are reconstructed field by field (never forwarded
 * verbatim), so exactly the checked fields reach the backend and the
 * PATCH presence semantics (`description: null` clears, absent leaves
 * untouched) are preserved.
 */

import * as path from "node:path";

import type {
  ProjectCreatePayload,
  ProjectSavePayload,
  ProjectUpdatePayload,
} from "./contract";

/** Outcome of one payload check: the typed value or a rejection reason. */
export type PayloadCheck<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: string };

/** Backend project ids are UUIDs (part 20, Validation: UUIDs). */
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function rejected<T>(reason: string): PayloadCheck<T> {
  return { ok: false, reason };
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Validate a single project-id argument (`[projectId]`). */
export function checkProjectIdArgs(args: readonly unknown[]): PayloadCheck<string> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (typeof candidate !== "string" || !UUID_PATTERN.test(candidate)) {
    return rejected("id-not-uuid");
  }
  return { ok: true, value: candidate };
}

/**
 * Validate a create payload (`[{ name, root_path, description? }]`) for
 * `project:create` / `backend:create-project`. Mirrors the backend's
 * request model: non-blank name, absolute root path, optional nullable
 * description, unknown fields rejected (the API uses `extra="forbid"`).
 */
export function checkCreateProjectArgs(
  args: readonly unknown[],
): PayloadCheck<ProjectCreatePayload> {
  if (args.length !== 1) {
    return rejected("argument-count");
  }
  const candidate = args[0];
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }

  const { name, root_path: rootPath } = candidate;
  if (typeof name !== "string" || name.trim().length === 0) {
    return rejected("name-invalid");
  }
  if (
    typeof rootPath !== "string" ||
    rootPath.includes("\0") ||
    !path.isAbsolute(rootPath)
  ) {
    return rejected("root-path-invalid");
  }

  const payload: { name: string; root_path: string; description?: string | null } = {
    name,
    root_path: rootPath,
  };
  for (const key of Object.keys(candidate)) {
    if (key === "name" || key === "root_path") {
      continue;
    }
    if (key !== "description") {
      return rejected("unexpected-field");
    }
    const description = candidate[key];
    if (description !== null && typeof description !== "string") {
      return rejected("description-invalid");
    }
    payload.description = description;
  }
  return { ok: true, value: payload };
}

/**
 * Validate the optional-field update body shared by
 * `backend:update-project` and `project:save`. `allowMarkOpened`
 * distinguishes the two: saving must never set recency (ADR-0007), so
 * `project:save` treats `mark_opened` as an unexpected field.
 */
function checkUpdateBody(
  candidate: unknown,
  allowMarkOpened: boolean,
): PayloadCheck<ProjectUpdatePayload> {
  if (!isPlainObject(candidate)) {
    return rejected("payload-not-object");
  }
  const body: {
    name?: string;
    description?: string | null;
    mark_opened?: boolean;
  } = {};
  for (const [key, value] of Object.entries(candidate)) {
    switch (key) {
      case "name":
        if (typeof value !== "string" || value.trim().length === 0) {
          return rejected("name-invalid");
        }
        body.name = value;
        break;
      case "description":
        if (value !== null && typeof value !== "string") {
          return rejected("description-invalid");
        }
        body.description = value;
        break;
      case "mark_opened":
        if (!allowMarkOpened) {
          return rejected("unexpected-field");
        }
        if (typeof value !== "boolean") {
          return rejected("mark-opened-invalid");
        }
        body.mark_opened = value;
        break;
      default:
        return rejected("unexpected-field");
    }
  }
  return { ok: true, value: body };
}

/** Validated `backend:update-project` arguments. */
export interface UpdateProjectArgs {
  readonly projectId: string;
  readonly updates: ProjectUpdatePayload;
}

/** Validate `[projectId, updates]` for `backend:update-project`. */
export function checkUpdateProjectArgs(
  args: readonly unknown[],
): PayloadCheck<UpdateProjectArgs> {
  if (args.length !== 2) {
    return rejected("argument-count");
  }
  const id = checkProjectIdArgs(args.slice(0, 1));
  if (!id.ok) {
    return id;
  }
  const updates = checkUpdateBody(args[1], true);
  if (!updates.ok) {
    return updates;
  }
  return { ok: true, value: { projectId: id.value, updates: updates.value } };
}

/** Validated `project:save` arguments. */
export interface SaveProjectArgs {
  readonly projectId: string;
  readonly edits: ProjectSavePayload;
}

/** Validate `[projectId, edits]` for `project:save`. */
export function checkSaveProjectArgs(
  args: readonly unknown[],
): PayloadCheck<SaveProjectArgs> {
  if (args.length !== 2) {
    return rejected("argument-count");
  }
  const id = checkProjectIdArgs(args.slice(0, 1));
  if (!id.ok) {
    return id;
  }
  const edits = checkUpdateBody(args[1], false);
  if (!edits.ok) {
    return edits;
  }
  return { ok: true, value: { projectId: id.value, edits: edits.value } };
}

/** Project fields the shell needs from a part 20 success envelope. */
export interface EnvelopeProject {
  readonly id: string;
  readonly name: string;
  readonly rootPath: string;
}

/**
 * Extract the project record from a part 20 success envelope
 * (`{ success: true, data: { id, name, root_path, … } }`). Returns null
 * when the payload is not a success envelope carrying a project — the
 * caller decides whether that is an error (`project:open` needs the
 * record for active-project state) or ignorable.
 */
export function extractProjectFromEnvelope(payload: unknown): EnvelopeProject | null {
  if (!isPlainObject(payload) || payload["success"] !== true) {
    return null;
  }
  const data = payload["data"];
  if (!isPlainObject(data)) {
    return null;
  }
  const id = data["id"];
  const name = data["name"];
  const rootPath = data["root_path"];
  if (
    typeof id !== "string" ||
    typeof name !== "string" ||
    typeof rootPath !== "string"
  ) {
    return null;
  }
  return { id, name, rootPath };
}
