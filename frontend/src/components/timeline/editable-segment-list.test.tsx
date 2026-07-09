/**
 * EditableSegmentList component tests (ADR-0006: jsdom + React Testing
 * Library; Phase 14 review workflow). The `useUpdateTranslation` mutation
 * hook runs for real against a real QueryClient; the transcript service
 * layer is mocked, matching every other component test in this codebase.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EditableSegmentList } from "@/components/timeline/editable-segment-list";
import { updateTranslation } from "@/services/transcript-service";
import type { Speaker, TranscriptSegment, Translation, TtsOutput } from "@/types/transcript";

vi.mock("@/services/transcript-service", () => ({
  updateTranslation: vi.fn(),
}));

const updateTranslationMock = vi.mocked(updateTranslation);

const segment: TranscriptSegment = {
  id: "segment-1",
  sequence: 0,
  startMs: 0,
  endMs: 1_500,
  text: "Hello there.",
  speakerId: "speaker-1",
  confidence: 0.9,
};

const speaker: Speaker = {
  id: "speaker-1",
  label: "SPEAKER_00",
  estimatedGender: "female",
  confidence: 0.8,
};

const translation: Translation = {
  id: "translation-1",
  segmentId: "segment-1",
  sourceText: "Hello there.",
  translatedText: "សួស្តី",
  provider: "ollama",
  reviewed: false,
  glossaryVersion: null,
};

const ttsOutput: TtsOutput = {
  id: "tts-1",
  segmentId: "segment-1",
  durationMs: 1_200,
  contentBase64: "ZmFrZQ==",
};

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("EditableSegmentList", () => {
  it("saves the edited translation on textarea blur", async () => {
    updateTranslationMock.mockResolvedValue({
      ...translation,
      translatedText: "អត្ថបទថ្មី",
    });
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[ttsOutput]}
        isLoading={false}
        isError={false}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: /khmer translation/i });
    fireEvent.change(textarea, { target: { value: "អត្ថបទថ្មី" } });
    fireEvent.blur(textarea);

    await waitFor(() => {
      expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
        translation.id,
        { translatedText: "អត្ថបទថ្មី" },
      );
    });
  });

  it("does not save when the textarea is blurred unchanged", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    const textarea = screen.getByRole("textbox", { name: /khmer translation/i });
    fireEvent.blur(textarea);

    expect(updateTranslationMock).not.toHaveBeenCalled();
  });

  it("saves the reviewed flag immediately on checkbox toggle", async () => {
    updateTranslationMock.mockResolvedValue({ ...translation, reviewed: true });
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    fireEvent.click(screen.getByRole("checkbox", { name: /reviewed/i }));

    await waitFor(() => {
      expect(updateTranslationMock).toHaveBeenCalledExactlyOnceWith(
        translation.id,
        { reviewed: true },
      );
    });
  });

  it("shows the TTS audio player when an output exists", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[ttsOutput]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(document.querySelector("audio")).not.toBeNull();
    expect(screen.queryByText(/not yet synthesized/i)).toBeNull();
  });

  it("shows 'not yet synthesized' when no TTS output exists", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(document.querySelector("audio")).toBeNull();
    expect(screen.getByText(/not yet synthesized/i)).not.toBeNull();
  });

  it("shows a save error inline without throwing", async () => {
    updateTranslationMock.mockRejectedValue(new Error("network down"));
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[segment]}
        speakers={[speaker]}
        translations={[translation]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    fireEvent.click(screen.getByRole("checkbox", { name: /reviewed/i }));

    await waitFor(() => {
      expect(screen.getByText(/failed to save/i)).not.toBeNull();
    });
  });

  it("shows an empty state when there are no segments", () => {
    renderWithClient(
      <EditableSegmentList
        transcriptId="transcript-1"
        segments={[]}
        speakers={[]}
        translations={[]}
        ttsOutputs={[]}
        isLoading={false}
        isError={false}
      />,
    );

    expect(screen.getByText(/no segments/i)).not.toBeNull();
  });
});
