# 22 FFmpeg Cookbook

> KhmerDub Studio Engineering Handbook Part 22 (Extended)

## Purpose

This document standardizes how KhmerDub Studio uses FFmpeg and FFprobe
for media analysis, transcoding, rendering, subtitle generation, and
audio synchronization.

------------------------------------------------------------------------

# Principles

-   Preserve original quality whenever possible.
-   Avoid unnecessary re-encoding.
-   Prefer hardware acceleration.
-   Keep commands deterministic.
-   Record every executed command in logs.

------------------------------------------------------------------------

# Tooling

-   FFmpeg
-   FFprobe
-   NVIDIA NVENC
-   CUDA (when available)

------------------------------------------------------------------------

# Import Workflow

``` text
Import
 ↓
FFprobe
 ↓
Metadata
 ↓
Validation
 ↓
Audio Extraction
 ↓
Waveform
 ↓
AI Pipeline
```

------------------------------------------------------------------------

# FFprobe Metadata

Collect:

-   Container
-   Duration
-   FPS
-   Width
-   Height
-   Bitrate
-   Audio codec
-   Sample rate
-   Channels
-   Rotation

Persist metadata in SQLite.

------------------------------------------------------------------------

# Audio Extraction

Reference command:

``` bash
ffmpeg -i input.mp4 -vn -ac 1 -ar 16000 output.wav
```

Speech recognition uses mono 16 kHz WAV.

------------------------------------------------------------------------

# Thumbnail Generation

Generate thumbnails at configurable intervals.

Recommended default:

-   Every 10 seconds
-   Maximum width 320 px

Cache generated thumbnails.

------------------------------------------------------------------------

# Waveform Generation

Requirements:

-   Single pass
-   Cached output
-   Reusable in timeline

Generate waveform data immediately after audio extraction.

------------------------------------------------------------------------

# Subtitle Export

Supported formats:

-   SRT
-   VTT
-   ASS

Support:

-   Khmer
-   Original
-   Bilingual

------------------------------------------------------------------------

# Audio Alignment

Process:

1.  Measure source duration
2.  Measure TTS duration
3.  Calculate offset
4.  Stretch or compress conservatively
5.  Insert pauses if required

Target synchronization within ±100 ms.

------------------------------------------------------------------------

# Audio Mixing

Supported modes:

-   Khmer only
-   Khmer + background music
-   Original audio
-   Future dual-language mix

Normalize loudness before final render.

------------------------------------------------------------------------

# Video Encoding

Preferred encoder:

-   h264_nvenc

Fallback:

-   libx264

Future:

-   AV1

Rendering presets:

-   Draft
-   Standard
-   High Quality
-   Archival

------------------------------------------------------------------------

# Resolution Handling

Preserve source resolution by default.

Optional exports:

-   720p
-   1080p
-   1440p
-   2160p

Never upscale unless requested.

------------------------------------------------------------------------

# Hardware Acceleration

Preferred order:

1.  NVIDIA NVENC
2.  CPU

Detect encoder availability during startup.

------------------------------------------------------------------------

# Temporary Files

Store:

-   Extracted audio
-   Mixed audio
-   Subtitle files
-   Preview videos
-   Render fragments

Automatically clean successful jobs.

------------------------------------------------------------------------

# Failure Recovery

Checkpoint after:

-   Audio extraction
-   Subtitle generation
-   Audio mixing
-   Final rendering

Resume from latest checkpoint.

------------------------------------------------------------------------

# Validation

Verify:

-   Output exists
-   Container playable
-   Duration acceptable
-   Audio synchronized
-   Subtitle timestamps valid

------------------------------------------------------------------------

# Performance

Recommendations:

-   Stream input files.
-   Avoid duplicate decoding.
-   Reuse extracted audio.
-   Limit simultaneous renders.
-   Prefer SSD storage for cache.

------------------------------------------------------------------------

# Logging

Record:

-   FFmpeg version
-   Command
-   Exit code
-   Duration
-   Encoder
-   Output size

------------------------------------------------------------------------

# Troubleshooting

Common failures:

-   Unsupported codec
-   Missing encoder
-   Corrupted media
-   Insufficient disk space
-   GPU unavailable

Provide actionable recovery messages.

------------------------------------------------------------------------

# Review Checklist

-   Metadata collected
-   Audio extracted
-   Waveforms cached
-   Subtitles generated
-   Audio aligned
-   Hardware acceleration verified
-   Output validated
-   Logs recorded

This cookbook defines the production media-processing workflow for
KhmerDub Studio.
