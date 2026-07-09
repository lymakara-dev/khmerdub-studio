/**
 * WaveformViewer component tests (ADR-0006: jsdom + React Testing
 * Library; Phase 14 design: SVG rendering, no canvas — this test suite
 * has no canvas-mocking dependency, so the component is queried the
 * same way as every other one here.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { WaveformViewer } from "@/components/timeline/waveform-viewer";
import type { Speaker, TranscriptSegment } from "@/types/transcript";
import type { WaveformPeaks } from "@/types/video";

afterEach(() => {
  cleanup();
});

const peaks: WaveformPeaks = {
  sampleRate: 16_000,
  durationMs: 4_000,
  peaks: Array.from({ length: 10 }, (_, index) => [-index - 1, index + 1] as [number, number]),
};

const speaker: Speaker = {
  id: "speaker-1",
  label: "SPEAKER_00",
  estimatedGender: "female",
  confidence: 0.8,
};

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 1_000,
  endMs: 2_000,
  text: "Hello there.",
  speakerId: "speaker-1",
  confidence: 0.9,
};

describe("WaveformViewer", () => {
  it("renders one bar per peak bucket", () => {
    render(<WaveformViewer peaks={peaks} segments={[]} speakers={[]} />);
    expect(screen.getAllByTestId("waveform-bucket")).toHaveLength(10);
  });

  it("renders a region overlay for each segment, labeled by its speaker", () => {
    render(<WaveformViewer peaks={peaks} segments={[segment]} speakers={[speaker]} />);
    const region = screen.getByTestId(`waveform-region-${segment.id}`);
    const ariaLabel = region.getAttribute("aria-label");
    expect(ariaLabel).toContain("SPEAKER_00");
  });

  it("renders no regions when there are no segments", () => {
    render(<WaveformViewer peaks={peaks} segments={[]} speakers={[]} />);
    expect(screen.queryAllByTestId(/waveform-region-/)).toHaveLength(0);
  });

  it("renders a segment region without a speaker label when unassigned", () => {
    const unassigned: TranscriptSegment = { ...segment, speakerId: null };
    render(<WaveformViewer peaks={peaks} segments={[unassigned]} speakers={[]} />);
    const region = screen.getByTestId(`waveform-region-${segment.id}`);
    const ariaLabel = region.getAttribute("aria-label");
    expect(ariaLabel).toContain("0:01");
  });

  it("keeps a real-amplitude 16-bit PCM peak's bar within the viewBox", () => {
    // Backend emits signed 16-bit PCM min/max pairs (range roughly
    // [-32768, 32767] — waveform.py `_SIGNED_16BIT_TYPECODE = "h"`).
    // An amplitude of 30,000 is representative of real speech; the bar's
    // `y`/`height` must stay within the 100-unit-tall viewBox, not
    // overflow it the way an 8-bit-sized divisor would.
    const loudPeaks: WaveformPeaks = {
      sampleRate: 16_000,
      durationMs: 1_000,
      peaks: [[-30_000, 30_000]],
    };
    render(<WaveformViewer peaks={loudPeaks} segments={[]} speakers={[]} />);
    const bar = screen.getByTestId("waveform-bucket");
    const y = Number(bar.getAttribute("y"));
    const height = Number(bar.getAttribute("height"));
    expect(y).toBeGreaterThanOrEqual(0);
    expect(y + height).toBeLessThanOrEqual(100);
  });
});
