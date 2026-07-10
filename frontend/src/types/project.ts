import { z } from "zod";

/**
 * Payload schemas for the project endpoints (`/api/v1/projects`, handbook
 * part 20; ADR-0007: projects are database records). Wire fields use the
 * backend's snake_case names; the schemas map them to camelCase for the
 * frontend, following the `systemInfoSchema` convention.
 */

/** A stored project as reported by the backend. */
export const projectSchema = z
  .object({
    id: z.string(),
    name: z.string(),
    root_path: z.string(),
    description: z.string().nullable(),
    thumbnail_path: z.string().nullable(),
    last_opened_at: z.string().nullable(),
    created_at: z.string().nullable(),
    updated_at: z.string().nullable(),
  })
  .transform((raw) => ({
    id: raw.id,
    name: raw.name,
    rootPath: raw.root_path,
    description: raw.description,
    thumbnailPath: raw.thumbnail_path,
    lastOpenedAt: raw.last_opened_at,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  }));

export type Project = z.output<typeof projectSchema>;

/**
 * Project list payload of `GET /api/v1/projects`. The backend orders it
 * most-recently-opened first (ADR-0007), so this list is also the recent
 * projects list.
 */
export const projectListSchema = z.array(projectSchema);

/**
 * Thumbnail payload of `GET /api/v1/projects/{id}/thumbnail` (Phase 17
 * WP-3; ADR-0017 via ADR-0010's base64 convention). `contentBase64` is
 * the thumbnail file's raw bytes base64-encoded, ready for a
 * `data:<mime>;base64,` URL. Both fields are null — a valid success
 * state, not an error — when the project has no thumbnail yet or its
 * stored path is unreadable on disk (most projects start that way).
 */
export const projectThumbnailSchema = z
  .object({
    content_base64: z.string().nullable(),
    mime_type: z.string().nullable(),
  })
  .transform((raw) => ({
    contentBase64: raw.content_base64,
    mimeType: raw.mime_type,
  }));

export type ProjectThumbnail = z.output<typeof projectThumbnailSchema>;

/** Input for creating a project (part 20, POST /projects). */
export interface ProjectCreateInput {
  readonly name: string;
  /** Absolute path of the project's media directory. */
  readonly rootPath: string;
  readonly description?: string | null;
}

/**
 * Partial project update (part 20, PATCH /projects/{id}). `description`
 * distinguishes "absent" (unchanged) from `null` (cleared); `markOpened`
 * is the ADR-0007 recency trigger — the backend stamps `last_opened_at`
 * with its own clock.
 */
export interface ProjectUpdateInput {
  readonly name?: string;
  readonly description?: string | null;
  readonly markOpened?: boolean;
}

/**
 * Pending UI edits flushed by the `project:save` shell command (ADR-0007:
 * save is an explicit flush through PATCH, never a recency change).
 */
export interface ProjectSaveInput {
  readonly name?: string;
  readonly description?: string | null;
}
