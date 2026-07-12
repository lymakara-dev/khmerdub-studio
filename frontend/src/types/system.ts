import { z } from "zod";

/**
 * Payload schema for `GET /api/v1/system/metrics` (part 15, Monitoring;
 * ADR-0020 WP-1/WP-3). Wire fields use the backend's snake_case names;
 * the schema maps them to camelCase for the frontend, following the
 * `queueStatusSchema`/`providerHealthSchema` convention. Every resource
 * figure the backend cannot measure on the current platform arrives as
 * `null` rather than a sentinel value (the same permissive posture as
 * `StdlibResourceManager`/`TorchGpuResourceManager`) — the UI renders an
 * explicit "unavailable" state for it instead of a misleading zero.
 */

/** One provider-backed stage's rolling-average recent latency. */
export const providerLatencySchema = z
  .object({
    provider_id: z.string(),
    stage: z.string(),
    average_duration_ms: z.number(),
    sample_count: z.number().int(),
  })
  .transform((raw) => ({
    providerId: raw.provider_id,
    stage: raw.stage,
    averageDurationMs: raw.average_duration_ms,
    sampleCount: raw.sample_count,
  }));

export type ProviderLatency = z.output<typeof providerLatencySchema>;

/**
 * CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency snapshot
 * reported by `GET /api/v1/system/metrics`.
 *
 * - `cpuLoadRatio`/`ramFreeBytes` are `null` when unmeasurable on this
 *   platform.
 * - `vramFreeBytes`/`vramTotalBytes` are `null` whenever `gpuAvailable` is
 *   `false` (no CUDA/torch, or a non-NVIDIA GPU).
 * - `diskFreeBytes`/`diskTotalBytes` are always reported (the stdlib
 *   resource manager's disk check has no "unavailable" case).
 */
export const systemMetricsSchema = z
  .object({
    cpu_load_ratio: z.number().nullable(),
    ram_free_bytes: z.number().int().nullable(),
    disk_free_bytes: z.number().int(),
    disk_total_bytes: z.number().int(),
    gpu_available: z.boolean(),
    vram_free_bytes: z.number().int().nullable(),
    vram_total_bytes: z.number().int().nullable(),
    queue_counts_by_status: z.record(z.string(), z.number()),
    queue_running_job_ids: z.record(z.string(), z.array(z.string())),
    queue_waiting_count: z.number().int(),
    provider_latency: z.array(providerLatencySchema),
  })
  .transform((raw) => ({
    cpuLoadRatio: raw.cpu_load_ratio,
    ramFreeBytes: raw.ram_free_bytes,
    diskFreeBytes: raw.disk_free_bytes,
    diskTotalBytes: raw.disk_total_bytes,
    gpuAvailable: raw.gpu_available,
    vramFreeBytes: raw.vram_free_bytes,
    vramTotalBytes: raw.vram_total_bytes,
    queueCountsByStatus: raw.queue_counts_by_status,
    queueRunningJobIds: raw.queue_running_job_ids,
    queueWaitingCount: raw.queue_waiting_count,
    providerLatency: raw.provider_latency,
  }));

export type SystemMetrics = z.output<typeof systemMetricsSchema>;
