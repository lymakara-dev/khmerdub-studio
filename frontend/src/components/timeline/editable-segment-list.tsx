import { useState } from "react";

import { useUpdateTranslation } from "@/hooks/use-transcripts";
import type { Speaker, TranscriptSegment, Translation, TtsOutput } from "@/types/transcript";

/**
 * Editable segment list for the Phase 14 review workflow — an editable
 * evolution of `video-list-item.tsx`'s read-only `TranscriptSegmentList`
 * (ADR-0011/ADR-0012/ADR-0013/ADR-0015), now letting a user correct a
 * segment's Khmer translation and mark it reviewed. Source English text,
 * timestamps, speaker label, and confidence stay read-only this phase
 * (Phase 14 design's explicit scope decision) — only `translatedText`
 * and `reviewed` are editable.
 */

interface EditableSegmentListProps {
  readonly transcriptId: string;
  readonly segments: readonly TranscriptSegment[] | undefined;
  readonly speakers: readonly Speaker[] | undefined;
  readonly translations: readonly Translation[] | undefined;
  readonly ttsOutputs: readonly TtsOutput[] | undefined;
  readonly isLoading: boolean;
  readonly isError: boolean;
}

export function EditableSegmentList({
  transcriptId,
  segments,
  speakers,
  translations,
  ttsOutputs,
  isLoading,
  isError,
}: EditableSegmentListProps) {
  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading transcript…</p>;
  }
  if (isError) {
    return (
      <p className="text-sm text-destructive">Failed to load the transcript.</p>
    );
  }
  if (segments === undefined || segments.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        This transcript has no segments.
      </p>
    );
  }
  const speakersById = new Map((speakers ?? []).map((speaker) => [speaker.id, speaker]));
  const translationsBySegmentId = new Map(
    (translations ?? []).map((translation) => [translation.segmentId, translation]),
  );
  const ttsOutputsBySegmentId = new Map(
    (ttsOutputs ?? []).map((ttsOutput) => [ttsOutput.segmentId, ttsOutput]),
  );
  return (
    <ol className="flex flex-col gap-3">
      {segments.map((segment) => {
        const speaker =
          segment.speakerId === null ? undefined : speakersById.get(segment.speakerId);
        const translation = translationsBySegmentId.get(segment.id);
        const ttsOutput = ttsOutputsBySegmentId.get(segment.id);
        return (
          <li key={segment.id} className="flex flex-col gap-1 rounded-md border p-3 text-sm">
            <div className="flex items-center gap-2 text-muted-foreground">
              <span className="font-mono text-xs">
                {formatDuration(segment.startMs)}–{formatDuration(segment.endMs)}
              </span>
              {speaker !== undefined && <span className="text-xs">{speaker.label}</span>}
            </div>
            <p className="text-foreground">{segment.text}</p>
            {translation !== undefined && (
              <TranslationRow
                transcriptId={transcriptId}
                translation={translation}
                ttsOutput={ttsOutput}
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

interface TranslationRowProps {
  readonly transcriptId: string;
  readonly translation: Translation;
  readonly ttsOutput: TtsOutput | undefined;
}

function TranslationRow({ transcriptId, translation, ttsOutput }: TranslationRowProps) {
  const [text, setText] = useState(translation.translatedText);
  const mutation = useUpdateTranslation(transcriptId);

  function handleBlur() {
    if (text.trim().length === 0 || text === translation.translatedText) {
      return;
    }
    mutation.mutate({ translationId: translation.id, translatedText: text });
  }

  function handleReviewedChange(checked: boolean) {
    mutation.mutate({ translationId: translation.id, reviewed: checked });
  }

  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1">
        <span className="sr-only">Khmer translation</span>
        <textarea
          className="w-full rounded-md border bg-transparent p-2 text-sm italic"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onBlur={handleBlur}
          rows={2}
        />
      </label>
      <label className="flex w-fit items-center gap-2 text-xs text-muted-foreground">
        <input
          type="checkbox"
          checked={translation.reviewed}
          onChange={(event) => handleReviewedChange(event.target.checked)}
          aria-label="Reviewed"
        />
        Reviewed
      </label>
      {mutation.isError && (
        <p className="text-xs text-destructive">Failed to save. Try again.</p>
      )}
      {ttsOutput !== undefined ? (
        <audio
          controls
          className="h-8 w-full max-w-xs"
          src={`data:audio/wav;base64,${ttsOutput.contentBase64}`}
        >
          Your browser does not support the audio element.
        </audio>
      ) : (
        <p className="text-xs text-muted-foreground">Not yet synthesized.</p>
      )}
    </div>
  );
}

/** Format a millisecond duration as `h:mm:ss`/`m:ss`. */
function formatDuration(durationMs: number): string {
  const totalSeconds = Math.max(0, Math.round(durationMs / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const paddedSeconds = seconds.toString().padStart(2, "0");
  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${paddedSeconds}`;
  }
  return `${minutes}:${paddedSeconds}`;
}
