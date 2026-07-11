import { z } from "zod";

/**
 * Payload schemas for the provider endpoints (`GET /api/v1/providers`,
 * `GET /api/v1/providers/health`, `POST /api/v1/providers/test`, handbook
 * part 20; ADR-0019). These payloads already arrive in the frontend's
 * naming style except `model_loaded`, which the schema maps to
 * `modelLoaded` for consistency with the rest of the codebase.
 */

/** The four registered provider categories (part 08). */
export const PROVIDER_CATEGORIES = [
  "speech",
  "diarization",
  "translation",
  "tts",
] as const;

export const providerCategorySchema = z.enum(PROVIDER_CATEGORIES);

export type ProviderCategory = z.infer<typeof providerCategorySchema>;

/** One provider's identity, as reported by `GET /api/v1/providers`. */
export const providerSchema = z.object({
  id: z.string(),
  name: z.string(),
  category: providerCategorySchema,
});

export type Provider = z.output<typeof providerSchema>;

/** Provider list payload of `GET /api/v1/providers` (metadata only). */
export const providerListSchema = z.array(providerSchema);

/** Health-check status vocabulary (part 18, Health Checks). */
export const PROVIDER_STATUSES = ["ok", "unavailable"] as const;

export const providerStatusSchema = z.enum(PROVIDER_STATUSES);

export type ProviderStatus = z.infer<typeof providerStatusSchema>;

/**
 * A provider's identity plus its self-reported health, as reported by
 * `GET /api/v1/providers/health` and `POST /api/v1/providers/test`
 * (ADR-0019).
 */
export const providerHealthSchema = z
  .object({
    id: z.string(),
    name: z.string(),
    category: providerCategorySchema,
    status: providerStatusSchema,
    version: z.string(),
    model: z.string(),
    model_loaded: z.boolean(),
  })
  .transform((raw) => ({
    id: raw.id,
    name: raw.name,
    category: raw.category,
    status: raw.status,
    version: raw.version,
    model: raw.model,
    modelLoaded: raw.model_loaded,
  }));

export type ProviderHealth = z.output<typeof providerHealthSchema>;

/** Health list payload of `GET /api/v1/providers/health` (all four). */
export const providerHealthListSchema = z.array(providerHealthSchema);
