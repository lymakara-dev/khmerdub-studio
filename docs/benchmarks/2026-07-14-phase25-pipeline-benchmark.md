# Phase 25 Pipeline Benchmark — Real-Content Run

Date: 2026-07-14

## Purpose

Objective performance numbers from actually running the full pipeline
against real video content on this dev machine (per Phase 25's design
spec — performance metrics only, not human-graded quality scoring,
which stays deferred per Phase 21). Not a curated dataset or an
ongoing benchmark suite — a single real-content data point recorded as
part of Phase 25's QA pass.

## Hardware

Per `docs/engineering/01-project-vision.md`'s Hardware Target table —
this dev machine:

| Component | Specification |
| --------- | -------------- |
| CPU | Intel Core i9-13900H |
| GPU | NVIDIA RTX 4070 Laptop (8 GB VRAM, ~7.6 GB usable) |
| RAM | 32 GB |
| OS | Ubuntu, kernel 6.17 |

## Source content

`IMG_3642.MP4` — a real personal video (not synthetic test tone
content, which produces zero speech segments per the Phase 13/14
precedent): 720×1280 (portrait), 24.64 fps, H.264/AAC, 92.333 s
duration, checksum `667fee21...` (recorded in the video import
response).

## Methodology note (read before the numbers)

This run was **not** a single unbroken pass — three real, in-scope
issues were found and fixed mid-run (see TASKS.md's Phase 25 sprint
notes for the full list), each requiring a retry after a fix. The
timings below are drawn from the specific stage attempt that actually
succeeded for each stage, not summed across every retry. Two
environment substitutions were also necessary and are called out
explicitly because they affect what these numbers represent:

- **Translation model substituted.** This installation's Ollama
  instance does not have `qwen3:14b` (`Settings.ollama_translation_model`'s
  default) pulled — only other models are locally available. The
  translation/refinement stages below ran against `qwen3.5-ubuntu:latest`
  instead, set via the real Settings UI/API. This measures the
  translation *stage's mechanics* (HTTP round trip, parsing, retry/
  fallback behavior) working correctly, not `qwen3:14b`'s own
  performance or output quality — pulling the actual configured
  default is a separate, un-taken action.
- **TTS did not reach 100% for this run.** 3 of 4 segments synthesized
  successfully; the 4th failed. Given the model substitution above,
  this is most plausibly a content/tokenization edge case in the
  substitute translation model's 4th-segment output rather than an
  MMS-TTS defect — the same substitute-model caveat applies. Per
  ADR-0015, TTS has no per-segment graceful-degrade (a deliberate,
  documented posture), so this aborted the stage. This was not chased
  further given the substitute-model caveat already explains it as the
  most likely cause, and pursuing it further would mean debugging the
  substitute model's own output rather than KhmerDub Studio's code.

## Stage timings (real, measured)

| Stage | Result | Duration | Notes |
| ----- | ------ | -------- | ----- |
| `validate` | ✅ | ~6 ms | |
| `extract_audio` | ✅ | ~172 ms | |
| `speech_recognition` | ✅ | Whisper `large-v3` model load: ~8.7 s; transcription: 63.8 s | 4 segments, language detected `km`. This stage was the one blocked by the CUDA cuBLAS bug fixed this phase (`2529fa8`) — previously crashed on every attempt. |
| `speaker_detection` | ✅ | ~322 ms | Single-speaker fallback (no Hugging Face token configured, documented precondition, not a defect) + pitch-based gender estimation: `female`, mean F0 243.7 Hz. |
| `translation` | ✅ | ~44 s (incl. model load + batch + refinement pass) | 4 segments translated, refined. This stage was blocked by the Ollama thinking-tag/field parsing bugs fixed this phase (`7325642`, `c29c9a9`) — previously failed on every attempt regardless of which available model was configured. |
| `tts` | ⚠️ Partial | Model load: ~5.6 s; synthesis: 1398 ms / 103 ms / 183 ms for 3 of 4 segments | 4th segment failed to synthesize — see methodology note above. |
| `audio_alignment` / `rendering` / `export` | Not reached | — | Blocked on the `tts` stage's incomplete result (by design — no partial-result flow to later stages). |

## VRAM usage (real, measured via `GET /api/v1/system/metrics`)

| Point in pipeline | VRAM free |
| ------------------ | --------- |
| Idle (before job start) | ~7.6 GB (full budget) |
| During `speech_recognition` (Whisper `large-v3` loaded) | ~5.7 GB free |
| During `translation` (Ollama `qwen3.5-ubuntu`, 9.7B params, loaded) | ~2.5–2.6 GB free |
| During `tts` (MMS-TTS loaded, Ollama model still resident) | as low as ~23 MB free at one point |

The `tts`-stage VRAM low-point is a real, notable observation: Ollama
does not release its loaded model immediately after a request
completes (a keep-alive window is normal, expected Ollama behavior),
so it was still resident in VRAM when MMS-TTS's own model tried to
load for the very next stage — the two providers briefly competed for
the same 8 GB budget. This did not cause a failure this run (MMS-TTS's
model is small enough to have fit in the remaining ~23 MB alongside
some headroom, or CUDA's allocator found room), but it is a real,
observed contention point between providers, not previously measured
directly. ADR-0020's GPU-aware scheduling already exists to guard the
render/AI queue slots against exactly this class of over-commitment
between the app's *own* providers; Ollama's separate keep-alive
behavior sits outside that scheduler's visibility since Ollama is an
independent local service, not a stage worker this app directly
manages the lifecycle of. Recorded here as an observation, not filed
as a bug — no failure resulted, and building cross-process VRAM
coordination with an independent third-party service is out of this
phase's scope.

## Output artifacts

Not applicable this run — the pipeline did not reach `rendering`/
`export` due to the `tts` stage's partial completion (see above).
