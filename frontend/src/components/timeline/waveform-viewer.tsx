import type { Speaker, TranscriptSegment } from "@/types/transcript";
import type { WaveformPeaks } from "@/types/video";

/**
 * Renders a video's ADR-0010 waveform peaks as an SVG (handbook part
 * 21 "WaveformViewer"; Phase 14 design: SVG, not `<canvas>` — this
 * frontend test suite has no canvas-mocking dependency, so SVG keeps
 * the component testable with React Testing Library like everything
 * else here). Purely a visual reference: each segment renders as a
 * colored region overlay positioned by `startMs`/`endMs` scaled against
 * `peaks.durationMs`, labeled by its speaker when one is assigned — no
 * click-to-seek or drag interaction this phase (Phase 14 design's
 * explicit scope decision).
 */

interface WaveformViewerProps {
  readonly peaks: WaveformPeaks;
  readonly segments: readonly TranscriptSegment[];
  readonly speakers: readonly Speaker[];
}

const VIEWBOX_HEIGHT = 100;
const VIEWBOX_WIDTH = 1000;

const SPEAKER_COLORS: readonly string[] = [
  "var(--color-primary)",
  "var(--color-info)",
  "var(--color-warning)",
  "var(--color-success)",
];

function speakerColor(speakerId: string | null, speakers: readonly Speaker[]): string {
  if (speakerId === null) {
    return "var(--color-muted-foreground)";
  }
  const index = speakers.findIndex((speaker) => speaker.id === speakerId);
  return SPEAKER_COLORS[index % SPEAKER_COLORS.length] ?? "var(--color-muted-foreground)";
}

function formatTimestamp(ms: number): string {
  const totalSeconds = Math.max(0, Math.round(ms / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

export function WaveformViewer({ peaks, segments, speakers }: WaveformViewerProps) {
  const speakersById = new Map(speakers.map((speaker) => [speaker.id, speaker]));
  const bucketWidth = VIEWBOX_WIDTH / peaks.peaks.length;

  return (
    <svg
      role="img"
      aria-label="Audio waveform"
      viewBox={`0 0 ${VIEWBOX_WIDTH} ${VIEWBOX_HEIGHT}`}
      className="h-24 w-full rounded-md border bg-accent/20"
      preserveAspectRatio="none"
    >
      {peaks.peaks.map(([min, max], index) => {
        // Peaks are signed 16-bit PCM min/max pairs (backend:
        // waveform.py `_SIGNED_16BIT_TYPECODE = "h"`, range
        // [-32768, 32767]) — the divisor must match that range, not
        // 8-bit's 128, or every real-speech bar overflows the viewBox.
        const scale = VIEWBOX_HEIGHT / 2 / 32_768;
        const top = VIEWBOX_HEIGHT / 2 - max * scale;
        const height = Math.max(1, (max - min) * scale);
        return (
          <rect
            key={index}
            data-testid="waveform-bucket"
            x={index * bucketWidth}
            y={top}
            width={Math.max(1, bucketWidth - 0.5)}
            height={height}
            fill="var(--color-foreground)"
            opacity={0.5}
          />
        );
      })}
      {segments.map((segment) => {
        const speaker =
          segment.speakerId === null ? undefined : speakersById.get(segment.speakerId);
        const x = (segment.startMs / peaks.durationMs) * VIEWBOX_WIDTH;
        const width = Math.max(
          1,
          ((segment.endMs - segment.startMs) / peaks.durationMs) * VIEWBOX_WIDTH,
        );
        const label =
          speaker !== undefined
            ? `${speaker.label}, ${formatTimestamp(segment.startMs)}`
            : formatTimestamp(segment.startMs);
        return (
          <rect
            key={segment.id}
            data-testid={`waveform-region-${segment.id}`}
            aria-label={label}
            x={x}
            y={0}
            width={width}
            height={VIEWBOX_HEIGHT}
            fill={speakerColor(segment.speakerId, speakers)}
            opacity={0.15}
            stroke={speakerColor(segment.speakerId, speakers)}
            strokeWidth={0.5}
          />
        );
      })}
    </svg>
  );
}
