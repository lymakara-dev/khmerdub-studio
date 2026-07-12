import { JOB_STATUSES, statusLabel } from "@/types/queue";
import type { SystemMetrics } from "@/types/system";

interface SystemHealthPanelProps {
  readonly metrics: SystemMetrics;
}

/**
 * Dashboard "System health" panel (part 15, Monitoring; ADR-0020 WP-3):
 * CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency, purely
 * presentational — the page supplies the `GET /api/v1/system/metrics`
 * snapshot via `useSystemMetrics`. Null resource figures (unmeasurable on
 * this platform) and a `false` `gpuAvailable` render an explicit
 * "unavailable"/"no GPU detected" caption rather than a misleading zero,
 * mirroring the backend resource managers' own permissive posture. The
 * queue-throughput row reuses `JOB_STATUSES`/`statusLabel` from
 * `types/queue.ts` so its labels match `QueueStatusPanel`'s exactly, even
 * though the two panels read from different endpoints (ADR-0020: the
 * metrics snapshot derives its queue figures from the same underlying
 * queue-status query `QueueStatusPanel` itself renders).
 */
export function SystemHealthPanel({ metrics }: SystemHealthPanelProps) {
  return (
    <div className="flex flex-col gap-4 rounded-lg border bg-background p-4">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat
          label="CPU load"
          value={
            metrics.cpuLoadRatio === null
              ? "Unavailable on this platform"
              : formatPercent(metrics.cpuLoadRatio)
          }
        />
        <Stat
          label="RAM free"
          value={
            metrics.ramFreeBytes === null
              ? "Unavailable on this platform"
              : formatBytes(metrics.ramFreeBytes)
          }
        />
        <Stat
          label="Disk free"
          value={`${formatBytes(metrics.diskFreeBytes)} of ${formatBytes(metrics.diskTotalBytes)}`}
        />
        <Stat label="GPU" value={formatGpu(metrics)} />
      </div>

      <div className="flex flex-col gap-2 border-t pt-3">
        <span className="text-xs font-medium text-muted-foreground">
          Queue throughput
        </span>
        <div className="flex flex-wrap gap-4">
          {JOB_STATUSES.map((status) => (
            <div key={status} className="flex flex-col">
              <span className="text-xs text-muted-foreground">
                {statusLabel(status)}
              </span>
              <span className="text-sm font-semibold tabular-nums">
                {metrics.queueCountsByStatus[status] ?? 0}
              </span>
            </div>
          ))}
        </div>
        <span className="text-xs text-muted-foreground">
          {metrics.queueWaitingCount} waiting to run
        </span>
      </div>

      <div className="flex flex-col gap-2 border-t pt-3">
        <span className="text-xs font-medium text-muted-foreground">
          Provider latency
        </span>
        {metrics.providerLatency.length === 0 ? (
          <span className="text-xs text-muted-foreground">
            No provider activity yet.
          </span>
        ) : (
          <ul aria-label="Provider latency" className="flex flex-col gap-1">
            {metrics.providerLatency.map((entry) => (
              <li
                key={`${entry.providerId}-${entry.stage}`}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground"
              >
                <span className="font-medium text-foreground">
                  {entry.providerId}
                </span>
                <span>{entry.stage}</span>
                <span>{formatAverageMs(entry.averageDurationMs)} avg</span>
                <span>
                  {entry.sampleCount} sample{entry.sampleCount === 1 ? "" : "s"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

interface StatProps {
  readonly label: string;
  readonly value: string;
}

function Stat({ label, value }: StatProps) {
  return (
    <div className="flex flex-col">
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="text-sm font-semibold">{value}</span>
    </div>
  );
}

/** GPU/VRAM caption: "no GPU detected", VRAM figures, or "detected" alone. */
function formatGpu(metrics: SystemMetrics): string {
  if (!metrics.gpuAvailable) {
    return "No GPU detected";
  }
  if (metrics.vramFreeBytes === null || metrics.vramTotalBytes === null) {
    return "Detected (VRAM unavailable)";
  }
  return `${formatBytes(metrics.vramFreeBytes)} VRAM free of ${formatBytes(metrics.vramTotalBytes)}`;
}

function formatPercent(ratio: number): string {
  return `${Math.round(ratio * 100)}%`;
}

/** Format a byte count as `12.3 GB` / `512 B`, matching common OS UIs. */
function formatBytes(bytes: number): string {
  if (bytes <= 0) {
    return "0 B";
  }
  const units = ["B", "KB", "MB", "GB", "TB"];
  const exponent = Math.min(
    Math.floor(Math.log(bytes) / Math.log(1024)),
    units.length - 1,
  );
  const value = bytes / 1024 ** exponent;
  return `${value.toFixed(exponent === 0 ? 0 : 1)} ${units[exponent]}`;
}

function formatAverageMs(averageDurationMs: number): string {
  return `${Math.round(averageDurationMs)} ms`;
}
