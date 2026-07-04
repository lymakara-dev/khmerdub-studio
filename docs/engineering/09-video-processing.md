# 09 Video Processing

> KhmerDub Studio Engineering Handbook Part 9 of 16

## Purpose

This document specifies the media processing subsystem. It defines how
video and audio are imported, transformed, synchronized, rendered,
validated, and exported.

------------------------------------------------------------------------

# Goals

-   Preserve original video quality
-   Produce synchronized Khmer audio
-   Support hardware acceleration
-   Resume interrupted renders
-   Minimize temporary storage
-   Stream large media instead of loading entire files into memory

------------------------------------------------------------------------

# Core Components

-   FFmpeg
-   FFprobe
-   NVIDIA NVENC
-   Audio Analyzer
-   Waveform Generator
-   Subtitle Generator
-   Render Pipeline

------------------------------------------------------------------------

# Media Pipeline

``` text
Import
 ↓
Validate
 ↓
FFprobe Analysis
 ↓
Extract Audio
 ↓
Generate Waveform
 ↓
AI Pipeline
 ↓
Generate Khmer Audio
 ↓
Timing Alignment
 ↓
Mix Audio
 ↓
Render Video
 ↓
Validate Output
 ↓
Export
```

------------------------------------------------------------------------

# Supported Input Formats

Video:

-   MP4
-   MOV
-   MKV
-   AVI
-   WEBM

Audio:

-   WAV
-   MP3
-   AAC
-   FLAC
-   OGG

Subtitles:

-   SRT
-   VTT
-   ASS

------------------------------------------------------------------------

# Validation

Verify before processing:

-   Codec
-   Resolution
-   Duration
-   Audio tracks
-   Frame rate
-   Corruption
-   Available disk space

Reject unsupported media early.

------------------------------------------------------------------------

# FFprobe

Extract metadata:

-   Width
-   Height
-   FPS
-   Duration
-   Bitrate
-   Codec
-   Audio channels
-   Sample rate

Persist metadata in SQLite.

------------------------------------------------------------------------

# Audio Extraction

Primary recognition format:

-   WAV
-   Mono
-   16 kHz

Preserve original audio for final mix.

------------------------------------------------------------------------

# Waveform Generation

Generate waveform data once.

Use for:

-   Timeline
-   Seeking
-   Editing
-   Region selection

Cache waveform output.

------------------------------------------------------------------------

# Thumbnail Generation

Generate:

-   Project thumbnail
-   Timeline previews
-   Preview strips

Use configurable intervals.

------------------------------------------------------------------------

# Audio Alignment

After TTS generation:

-   Measure duration
-   Insert pauses
-   Compress silence
-   Stretch speech conservatively

Target synchronization within ±100 ms where practical.

------------------------------------------------------------------------

# Loudness

Normalize Khmer audio before rendering.

Targets:

-   Consistent perceived volume
-   No clipping
-   Preserve dialogue clarity

------------------------------------------------------------------------

# Audio Mixing

Modes:

-   Khmer only
-   Khmer + background music
-   Original only
-   Future dual-language mode

------------------------------------------------------------------------

# Subtitle Generation

Generate:

-   SRT
-   WebVTT
-   ASS

Options:

-   Original
-   Khmer
-   Bilingual

------------------------------------------------------------------------

# Rendering

Preferred encoder:

-   NVIDIA NVENC

Fallback:

-   libx264
-   libx265

Support configurable quality presets.

------------------------------------------------------------------------

# Export Formats

Video:

-   MP4
-   MOV
-   MKV

Audio:

-   WAV
-   MP3

Text:

-   SRT
-   VTT
-   TXT
-   JSON transcript

------------------------------------------------------------------------

# Rendering Queue

Each render records:

-   Job ID
-   Progress
-   Frame count
-   ETA
-   Encoder
-   Output path

Support pause, cancel, and retry.

------------------------------------------------------------------------

# Temporary Files

Store:

-   Extracted audio
-   Intermediate audio
-   Waveforms
-   Render fragments

Automatically remove after successful export unless debugging is
enabled.

------------------------------------------------------------------------

# Performance

Guidelines:

-   Prefer NVENC on supported hardware.
-   Avoid unnecessary transcoding.
-   Reuse extracted audio.
-   Stream files.
-   Cache metadata.

------------------------------------------------------------------------

# Failure Recovery

Checkpoint after:

-   Metadata extraction
-   Audio extraction
-   Translation
-   TTS
-   Rendering

Resume from the last completed checkpoint.

------------------------------------------------------------------------

# Quality Validation

Before marking complete:

-   Output exists
-   Output playable
-   Duration within tolerance
-   Audio synchronized
-   Subtitle timestamps valid
-   No missing segments

------------------------------------------------------------------------

# Logging

Capture:

-   Encoder
-   Render duration
-   FPS
-   GPU utilization
-   Output size
-   Failures

------------------------------------------------------------------------

# Future Enhancements

-   AV1 hardware encoding
-   HDR preservation
-   Multi-track exports
-   Lip-sync integration
-   Distributed rendering

------------------------------------------------------------------------

# Review Checklist

-   Validation complete
-   Metadata stored
-   Waveforms cached
-   Audio aligned
-   Output verified
-   Temporary files cleaned
-   Logs written

This specification governs all media processing and rendering within
KhmerDub Studio.
