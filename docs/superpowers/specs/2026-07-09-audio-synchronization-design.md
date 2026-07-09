# Phase 15 Design: Audio Synchronization

Date: 2026-07-09
Status: Approved (brainstorming), pending implementation plan

## Context

ROADMAP.md's Phase 15 is "Audio Synchronization." IMPLEMENTATION_SPEC.md's
matching entry (its "Phase 12" under the established +3 offset between the
two documents' numbering — confirmed via Phase 13/14's own closures, which
mapped ROADMAP Phase 13→spec Phase 10 and ROADMAP Phase 14→spec Phase 11)
is "Audio Alignment": Build list "Speed matching / Pause insertion /
Synchronization," Definition of Done "Audio synchronized." The engineering
handbook (parts 07 Stage 14, 09, 22) all describe the same algorithm:
measure each segment's original duration against its synthesized Khmer TTS
duration, stretch or compress conservatively, insert pauses/padding to
close the gap, targeting synchronization within ±100ms.

Two things already exist that this phase depends on:

* ADR-0008's canonical `STAGE_ORDER` already reserves `audio_alignment` as
  the 7th of 9 pipeline stages, currently a `NoOpStageWorker` placeholder
  (`backend/app/workers/registry.py`) — next in line to become real,
  following the same one-stage-per-phase replacement pattern as every
  prior phase since 8.
* ADR-0013 (Phase 11) already added `translations.segment_id` specifically
  because, at the time, "a later phase (Audio Alignment, Rendering) has no
  way to place a translated/dubbed line back at its original segment's
  timing" without it. That gap is already closed: `TranscriptSegment.
  start_ms`/`end_ms` (original timing, since Phase 9) and `TtsOutput.
  duration_ms` (synthesized audio duration, since Phase 13) are both
  already available per segment.

## Decision: scope

Phase 15 delivers real per-segment audio digital signal processing, not
just computing/storing timing numbers for a later phase to act on — the
handbook treats "Audio Alignment" as its own stage, distinct from the
later Rendering phase's "Audio Mixing," and ADR-0008 already reserves a
dedicated stage slot for it.

* Each segment is aligned **independently**, toward its own
  `start_ms`/`end_ms` window only — no cross-segment cascading timeline
  renegotiation (e.g. shifting segment 4+ because segment 3 ran long).
  Any residual cross-segment drift is Rendering's concern when it
  assembles the final timeline, not this stage's.
* Time-stretch/compress is bounded to **±15%** (ffmpeg `atempo` clamped to
  0.85–1.15×) before falling back to padding/trimming instead of further
  distorting speech. This is a named constant, not a `Settings` value —
  matching ADR-0010's waveform bucket-count precedent (an algorithmic
  parameter, not user-facing configuration).
* If the aligned audio is still **shorter** than the segment's window
  after stretching, pad with trailing silence to exactly match — simple
  trailing padding, not mid-speech pause redistribution (a much harder,
  NLP-adjacent problem, out of scope).
* If the aligned audio is still **longer** than the segment's window even
  after the ±15% compression bound, it is never truncated (cutting off
  speech mid-word is worse than imperfect timing). It's left as-is if it
  still fits before the next segment's `start_ms` (or the video's
  `duration_ms` for the last segment); if it would overflow past that
  ceiling too, it's still left as-is, but flagged with a logged
  per-segment sync warning.

## Decision: storage — refine `TtsOutput` in place

The `audio_alignment` stage overwrites the same `TtsOutput` row's
`audio_path`/`duration_ms`/checksum with the aligned version, immediately
after the `tts` stage creates it within the same job run. No new schema,
no new column, no new table. This mirrors Phase 12 (Khmer Refinement)'s
precedent exactly: `TranslationWorker` refined `Translation.translated_text`
in place within the same stage/row rather than tracking raw-vs-refined
separately, because a full pipeline re-run regenerates everything from
scratch anyway (the `tts` stage's delete-then-insert re-run behavior,
ADR-0015, makes a separate "original synthesis" copy unnecessary — nothing
downstream needs it once alignment has run in the same pass).

## Decision: failure posture — graceful degrade per segment

Mirrors Phase 12's refinement posture, not Phase 13's TTS posture. Raw
synthesized audio is already usable on its own (just imperfectly synced);
alignment is a refinement of already-usable audio, not a hard requirement
like the synthesis itself (ADR-0015's "no graceful degrade" reasoning for
TTS — an incomplete dub isn't usable — does not extend to alignment,
since a dub with unaligned-but-present audio is still usable). A single
segment's alignment failure (e.g. an `atempo`/ffmpeg subprocess error)
logs a warning and leaves that segment's existing `TtsOutput` row
untouched, rather than failing the stage or job.

## Algorithm design

New pure function in `backend/app/infrastructure/ffmpeg/audio_alignment.py`:

```
align_audio(source_wav: Path, target_duration_ms: int, ceiling_ms: int,
            max_stretch_ratio: float = 0.15) -> AlignedAudio
```

1. Read the source WAV's actual duration (mirrors `audio_extraction.py`'s
   WAV-reading conventions).
2. `ratio = actual_duration_ms / target_duration_ms`, clamped to
   `[1 - max_stretch_ratio, 1 + max_stretch_ratio]` (i.e. `[0.85, 1.15]`
   at the default). This is `atempo`'s *speed* multiplier, not a
   duration ratio: `atempo=2.0` plays twice as fast (half the
   duration), so `new_duration = old_duration / atempo`. Solving for
   the `atempo` value that turns `actual_duration_ms` into
   `target_duration_ms` gives `actual/target`, not `target/actual` —
   audio that's shorter than its target needs to play *slower*
   (`atempo < 1`), which only falls out of the `actual/target` form.
3. If `ratio != 1.0`, apply ffmpeg's `atempo` filter at that ratio via a
   synchronous `subprocess.run` — `align_audio` itself is a plain sync
   function, exactly like `extract_audio`/`generate_waveform`/
   `generate_thumbnail`; none of this codebase's ffmpeg wrappers are
   `async def` themselves. The `AudioAlignmentWorker` bridges the sync
   call via `asyncio.to_thread` at the call site, the same
   sync-work-in-async-engine pattern every other real worker already
   uses (see `extract_audio_worker.py`'s own docstring on this).
4. If the stretched/compressed result is still shorter than
   `target_duration_ms`, pad with trailing silence to match exactly.
5. If still longer than `target_duration_ms`: leave as-is if it fits
   within `ceiling_ms`; leave as-is regardless if it doesn't, but return
   `within_ceiling: bool = False` so the caller can log the sync warning.
   Never truncate.
6. Returns an `AlignedAudio` dataclass: the output WAV path, its actual
   duration, and `within_ceiling`.

New real `AudioAlignmentWorker` (`backend/app/workers/audio_alignment.py`)
replaces the `Stage.AUDIO_ALIGNMENT` no-op in the registry
(`default_stage_registry()`). For each of the transcript's segments, in
`sequence` order, that has both a `Translation` and a `TtsOutput`:
computes `target_duration_ms = segment.end_ms - segment.start_ms` and
`ceiling_ms` (the next segment's `start_ms`, or the video's `duration_ms`
for the last segment), calls `align_audio`, and on success overwrites
that `TtsOutput` row's `audio_path`/`duration_ms`/checksum in place (the
existing `SqliteTranslationRepository.save_tts_output`, unchanged). A
segment with no `Translation` or no `TtsOutput` yet is skipped, not an
error (mirrors every prior stage's "upstream stage hasn't produced data
yet" posture). On a segment-level failure: log a warning, leave that
`TtsOutput` row untouched, continue to the next segment — the stage
itself always completes (unlike `tts`'s all-or-nothing posture).

## Data flow

No new schema, no new `Settings`, no new API endpoint, no new IPC
channel. `GET /transcripts/{id}/tts-outputs` (existing, ADR-0015) already
returns whatever `TtsOutput.audio_path`/`duration_ms` currently point to
— once this stage runs, that's the aligned audio, transparently, with no
frontend change needed. The per-segment sync-ceiling-overflow warning is
logged only this phase (matching the "don't over-build" posture); a
frontend indicator for sync issues is a natural future extension, not
built here.

## Testing

Following this codebase's established pattern for ffmpeg-level code
(`test_ffmpeg_audio_extraction.py`, `test_ffmpeg_waveform.py`): real tiny
synthetic WAV fixtures processed through real `ffmpeg`/`atempo`
subprocess calls, not mocked — this project only fakes AI *model*
providers (Whisper/Ollama/MMS-TTS/Pyannote), never deterministic ffmpeg
subprocess operations.

* `align_audio` unit tests: within-bound stretch (ratio inside ±15%,
  audio speeds up/slows down, duration lands within a few ms of target),
  within-bound compress, exceeds-bound-then-pads-with-silence,
  exceeds-bound-overflow-but-fits-ceiling, exceeds-bound-overflow-past-
  ceiling (asserts `within_ceiling is False`, asserts audio is NOT
  truncated — still contains all original samples).
* `AudioAlignmentWorker` tests: mirrors `TtsWorker`'s test shape — full
  stage run against a fake segment/translation/TTS-output set (real
  `align_audio` against real tiny WAV fixtures, not a fake provider,
  since there's no provider abstraction here), in-place `TtsOutput`
  update verified via re-fetch, segment with no `Translation`/`TtsOutput`
  skipped without failing, a forced `align_audio` failure on one segment
  leaves that segment's `TtsOutput` untouched while other segments still
  process normally (the graceful-degrade path), last-segment ceiling
  correctly falls back to the video's `duration_ms`.
* Live check: same CDP-driven technique used every phase since 8, with
  the same expected environmental limitation (the synthetic test video
  has no real speech, so this stage's zero-segments skip path is what
  the live UI actually exercises) — compensated by the same
  direct-component supplementary verification technique used every phase
  since 8: real `AudioAlignmentWorker` + real `align_audio` + real
  database against a real synthesized segment, confirming the `TtsOutput`
  row's audio actually changed duration/checksum and the new WAV is
  valid (`ffprobe`).

## Explicitly out of scope (deferred to a later phase)

* Cross-segment cascading timeline adjustment (shifting later segments
  to absorb an earlier segment's overflow) — Rendering's concern, if
  ever needed.
* Mid-speech pause redistribution / natural pause-point detection — only
  simple trailing-silence padding is built.
* A configurable stretch-bound `Settings` value — the ±15% bound is a
  fixed constant this phase.
* A frontend indicator for segments that overflowed their sync ceiling —
  the warning is logged only.
* Any change to `GET /transcripts/{id}/tts-outputs` or the Phase 14
  review UI — both already transparently serve whatever `TtsOutput`
  currently points to.
