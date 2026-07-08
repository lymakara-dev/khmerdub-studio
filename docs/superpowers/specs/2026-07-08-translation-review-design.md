# Phase 14 Design: Translation Review

Date: 2026-07-08
Status: Approved (brainstorming), pending implementation plan

## Context

ROADMAP.md's Phase 14 is named "Timeline Editor." IMPLEMENTATION_SPEC.md's
Definition of Done for this phase is narrower than that name suggests:
"Timeline editable," with a Build list of Timeline / Waveforms / Speaker
regions / Subtitle regions. The engineering handbook's aspirational spec
(`docs/engineering/21-ui-component-specification.md`) describes a much
larger system: a multi-track drag/split/merge NLE-style timeline (Video /
Original Audio / Khmer Audio / Subtitle / Speaker Regions tracks) plus a
separate "Transcript Editor" component (Edit/Approve/Restore/Search/
Replace) plus a synced video-player preview panel.

Every prior phase (6, 10, 11, 12, 13) deliberately scoped down from the
handbook's aspirational spec to something concrete rather than building
the whole vision in one shot. This phase follows the same posture.

Two things already exist in the codebase that anticipate this phase:

* ADR-0010 generates JSON waveform peaks (`{sampleRate, durationMs,
  peaks: [[min, max], ...]}`, 1000 buckets) specifically because "a
  fixed-resolution image can't redraw cleanly at arbitrary Timeline
  (Phase 14) zoom levels, while peak data can," and explicitly defers
  10-second preview-strip thumbnails "until Phase 14's Timeline actually
  consumes them."
* `translations.reviewed` and `translations.glossary_version` columns
  (ADR-0013) and their API fields already exist, read-only. The API
  docstring for `TranslationData.reviewed` says it "anticipates the
  future review workflow." `video-list-item.tsx`'s component doc
  explicitly lists "no editing, 'mark as reviewed', re-synthesis, or
  voice-selection UI" as "later-phase concerns."

## Decision: scope

Phase 14 delivers a **translation review & correct workflow**, not a
visual multi-track timeline editor:

* Editable: Khmer translation text (`translations.translated_text`) and
  the `reviewed` flag. Source English transcript text and segment
  timing (`start_ms`/`end_ms`) are NOT editable this phase — correcting
  ASR output/timing is a transcription-accuracy concern, distinct from
  translation review.
* A waveform IS rendered (ADR-0010's peak data was generated for this
  purpose) as a visual reference with segment/speaker region overlays —
  but with no click-to-seek, no drag-to-trim, no multi-track layout.
  This satisfies the Build list's "Waveforms"/"Speaker regions"/
  "Subtitle regions" items as visual markers rather than an interactive
  NLE.
* A full multi-track drag/split/merge timeline, synced video-player
  preview, and Transcript Editor's Search/Replace/Restore actions are
  explicitly deferred to a later phase.

## Decision: stale TTS handling

Editing a segment's `translated_text` deletes that segment's
`TtsOutput` row (a new narrow repository method,
`delete_tts_output_for_translation`, matching ADR-0015's
`delete_tts_outputs_for_transcript` "don't touch unrelated rows"
posture) in the same transaction as the text update. The UI then shows
"not yet synthesized" for that segment. Re-synthesizing is done by
re-running the existing `tts` queue stage — no new on-demand synthesis
endpoint is introduced this phase.

Toggling `reviewed` alone does not affect `TtsOutput`.

## Backend design

New endpoint: `PATCH /transcripts/translations/{translation_id}`,
mirroring `ProjectUpdateRequest`/`update_project` (Phase 5) exactly —
partial update via Pydantic's `model_fields_set`, not sentinel values.

```
TranslationUpdateRequest {
  translated_text?: str   # non-empty after trim, else 422 VALIDATION_ERROR
  reviewed?: bool
}
```

New domain function `translation_commands.update_translation()`:
applies the requested field changes; if `translated_text` is present in
the request, also deletes the segment's `TtsOutput` row via the new
repository method. Returns the updated `TranslationData` (existing
response model already has `reviewed`/`glossary_version`, no schema
change needed there). 404 if the translation id doesn't exist.

No queue/stage involvement — this is a direct CRUD-style write, the
same category as `update_project`, not a pipeline stage.

## Frontend design

**Route reconciliation (discovered during plan file-mapping, not at
brainstorming time):** the app already has a "Timeline" sidebar entry
and an empty `TimelinePage` placeholder at `/timeline`
(`frontend/src/pages/timeline-page.tsx`), scaffolded early with a
description of the full aspirational vision. No new nav entry is added.
Instead:

* `/timeline` (existing route, existing nav entry) becomes a list of
  videos that have translations — reusing the "which video" affordance
  `video-list-item.tsx` already half-provides, but as its own page since
  a review session needs the full viewport.
* `/timeline/:videoId` (new nested route) is the actual editor: waveform
  + editable segment list for one video. A later phase's real
  multi-track timeline would naturally extend this same route rather
  than needing another one.

Page composition:

* `WaveformViewer` — new component, renders ADR-0010's JSON peaks as an
  inline SVG (a `<rect>` per bucket plus a `<rect>` per segment region,
  colored by speaker) rather than `<canvas>`: this codebase's frontend
  test suite has no canvas mocking dependency (jsdom doesn't implement
  `getContext('2d')`) and every other component here is tested with
  React Testing Library queries against rendered elements, so SVG keeps
  `WaveformViewer` testable the same way as the rest of the app, at a
  scale (1000 buckets) SVG handles fine. Data comes from a new
  `useVideoWaveform` hook that fetches `GET /videos/{id}/assets`
  (existing endpoint), finds the `waveform` asset, and `JSON.parse`s its
  decoded base64 payload. No new backend endpoint needed.
* An editable version of the existing segment list (currently read-only
  inside `video-list-item.tsx`'s `TranscriptSegmentList`): each row's
  Khmer translation becomes a `<textarea>` (save on blur via a new
  `useUpdateTranslation` mutation hook) plus a "Reviewed" checkbox
  (saves immediately on toggle). The existing inline `<audio controls>`
  player still renders when a `TtsOutput` exists; after an edit clears
  it, the row shows "not yet synthesized" instead.
* `video-list-item.tsx`'s existing expandable transcript panel stays
  read-only and gains a "Review & Edit" link to `/timeline/:videoId`,
  rather than growing further itself — keeps that row's existing
  "purely presentational" framing intact.

Mutation behavior: `useUpdateTranslation` follows the same pattern as
every existing mutation hook in this app (`useCreateProject`,
`useRenameProject`, `useImportVideos`, `useDeleteVideo` — all
invalidate-on-success, none use optimistic `onMutate`/rollback, so this
introduces no new pattern): on success it invalidates the transcript's
translations query, and additionally the TTS-outputs query when
`translated_text` was part of the request, so the row's now-deleted
audio disappears once the mutation settles.

## Error handling

* Blank `translated_text` after trim → `422 VALIDATION_ERROR` (Pydantic
  `field_validator`, the same mechanism `ProjectCreateRequest.validate_name`
  already uses), surfaced inline on the row
  as plain text (`<p className="text-destructive">`, the same pattern
  `TranscriptSegmentList`'s existing error state already uses — there is
  no dedicated `ErrorBanner` component in this codebase yet despite the
  handbook listing one; no toast/global notification system exists
  either).
* The mutation hook's own `isError`/`error` state (TanStack Query)
  drives that inline message; no manual rollback is needed since nothing
  is applied optimistically.
* Concurrent multi-client edits are out of scope — single-user desktop
  app, consistent with every prior phase's posture.

## Testing

* Backend: unit tests for `update_translation` (partial update via
  `model_fields_set`; `TtsOutput` deleted when text changes; not deleted
  when only `reviewed` toggles; 404 on unknown id; 422 on blank text)
  plus one `TestClient` API test, following the existing per-endpoint
  test file convention.
* Frontend: `useUpdateTranslation` hook test (fires PATCH with the
  correct payload, invalidates translations/TTS-outputs queries on
  success); page/segment-row tests (edit text → PATCH fires with correct
  payload; toggle reviewed; TTS player disappears after an edit clears
  its output); `WaveformViewer` test rendering peaks + segment region
  overlays from fixture data.
* Live check: same CDP-driven technique used in Phases 10–13. Since the
  synthetic test video produces zero real segments, the review
  workflow's actual behavior is verified via the direct-component path:
  a real `update_translation()` call against a real DB row, confirming
  the `TtsOutput` row is actually deleted and the API response reflects
  the edit — the same compensating technique used every phase since 8.

## Explicitly out of scope (deferred to a later phase)

* Editing source English transcript text or segment timing
  (`start_ms`/`end_ms`).
* Multi-track drag/split/merge timeline editing (Video / Original Audio
  / Khmer Audio / Subtitle tracks as separate draggable tracks).
* Synced video-player preview panel.
* Click-to-seek/scrub on the waveform.
* Search/Replace across segments, "Restore" (undo) of a translation
  edit.
* On-demand re-synthesis triggered directly from the review page (use
  the existing `tts` queue stage instead).
* Voice selection / re-synthesis with alternate voices (still blocked
  on MMS-TTS's single-voice limitation, per ADR-0015 — unrelated to
  this phase).
