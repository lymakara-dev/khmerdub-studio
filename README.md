# KhmerDub Studio

KhmerDub Studio is a desktop AI localization application that translates
spoken video content into natural, fluent Khmer — importing videos,
transcribing and translating speech, synthesizing Khmer audio, and
rendering a dubbed export, as a batch-first, resumable pipeline.

## Features

- Batch video import with a persistent, resumable processing queue
  (crash-safe: stages checkpoint and recover automatically).
- Speech recognition (Faster-Whisper) and speaker diarization.
- Translation via cloud providers (Gemini, OpenAI, Google) or fully
  local inference (Ollama) — provider-agnostic by design.
- Khmer text-to-speech (MMS-TTS) with automatic audio/timing alignment
  to the original video's pacing.
- FFmpeg-based rendering and export to MP4/MOV/MKV/WAV/MP3, plus
  SRT/VTT subtitles (original, Khmer, and bilingual).
- Project and asset management, including thumbnails and derived-media
  cleanup.
- A Settings UI for provider configuration and a live performance
  dashboard (GPU/VRAM-aware scheduling).
- A plugin system for registering third-party Speech/Translation/TTS
  providers via a `manifest.toml`.

See `ROADMAP.md` for the full phase-by-phase history.

## Install

### Packaged (Linux AppImage)

No public release is published yet. Build the AppImage yourself:

```bash
uv sync --extra dev
cd frontend
npm ci
npm run package
```

This produces a standalone `.AppImage` under `frontend/release/` with a
bundled Python runtime — no `uv`, Python, or source checkout needed on
the machine that runs it. Linux only, AppImage only, for now.

### From source (development)

Prerequisites:

- Python 3.13 and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22
- `ffmpeg`/`ffprobe` available on `PATH`
- (Optional) [Ollama](https://ollama.com/) running locally, for local
  (non-cloud) translation

Setup:

```bash
uv sync --extra dev
cd frontend
npm ci
npm run dev:electron
```

`npm run dev:electron` starts the Vite dev server and Electron together,
and Electron itself spawns the backend
(`uv run --extra dev python -m uvicorn backend.app.main:app`) — there is
no separate manual backend-start step.

Optional: copy `.env.example` to `.env` at the repo root to override
backend defaults (`KHMERDUB_HOST`, `KHMERDUB_PORT`, `KHMERDUB_LOG_LEVEL`,
`KHMERDUB_LOG_DIRECTORY`, `KHMERDUB_DATA_DIRECTORY`, or
`KHMERDUB_DATABASE_URL`).

## License

KhmerDub Studio is licensed under the [PolyForm Noncommercial License
1.0.0](./LICENSE) — noncommercial use only.

**This is a hard constraint, not a formality**: the bundled default
Khmer text-to-speech provider, [MMS-TTS](https://huggingface.co/facebook/mms-tts-khm),
is separately licensed CC-BY-NC-4.0 (noncommercial only). This has been
a known project constraint since Phase 13 and MUST be revisited before
any commercial-release decision — see ADR-0015 and ADR-0024 in
`ARCHITECTURE_DECISIONS.md`.

## Contributing

See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for how to set up a dev
environment, run the quality gates, and submit changes.
