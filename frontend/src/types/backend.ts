import { z } from "zod";

/**
 * Payload schemas for the backend foundation endpoints
 * (`GET /api/v1/health`, `GET /api/v1/system`).
 */

/** Health payload reported by `GET /api/v1/health`. */
export const backendHealthSchema = z.object({
  status: z.string(),
  database: z.string(),
});

export type BackendHealth = z.infer<typeof backendHealthSchema>;

/**
 * Runtime information reported by `GET /api/v1/system`. Wire fields use the
 * backend's snake_case names; the schema maps them to camelCase for the
 * frontend.
 */
export const systemInfoSchema = z
  .object({
    name: z.string(),
    version: z.string(),
    environment: z.string(),
    python_version: z.string(),
    platform: z.string(),
  })
  .transform((raw) => ({
    name: raw.name,
    version: raw.version,
    environment: raw.environment,
    pythonVersion: raw.python_version,
    platform: raw.platform,
  }));

export type SystemInfo = z.output<typeof systemInfoSchema>;
