# docs/specifications/rendering/ffmpeg.md

# FFmpeg Rendering Specification

Version: 1.0

Status: Active

Owner: Media Processing Team

---

# Purpose

This document defines the complete media processing and rendering pipeline for KhmerDub Studio.

It specifies how FFmpeg and FFprobe are used to analyze, process, synchronize, and export video projects.

This document is the authoritative reference for all rendering operations.

---

# Design Goals

The rendering pipeline must:

* Preserve original video quality.
* Produce synchronized Khmer audio.
* Support GPU acceleration.
* Resume interrupted renders.
* Generate deterministic output.
* Support multiple export formats.
* Operate efficiently on the target hardware.

---

# Supported Tools

Core tools

* FFmpeg
* FFprobe

Hardware acceleration

* NVIDIA NVENC
* NVIDIA CUDA

Future support

* Intel Quick Sync
* AMD AMF

---

# Rendering Pipeline

```text id="7m82fd"
Import Video

↓

Analyze Media

↓

Extract Audio

↓

Generate Waveform

↓

Speech Recognition

↓

Translation

↓

Khmer TTS

↓

Audio Alignment

↓

Audio Mixing

↓

Subtitle Generation

↓

Video Encoding

↓

Quality Validation

↓

Export
```

Each stage produces checkpoints for recovery.

---

# Supported Input Formats

Video

```text id="j3ktcn"
mp4
mov
mkv
avi
webm
m4v
```

Audio

```text id="5g5v2v"
wav
mp3
aac
ogg
flac
m4a
```

Subtitle

```text id="xqv9ww"
srt
vtt
ass
```

Unsupported formats are rejected before processing.

---

# FFprobe Analysis

Extract the following metadata:

* Container
* Duration
* File size
* Width
* Height
* Frame rate
* Video codec
* Audio codec
* Bitrate
* Rotation
* Audio channels
* Sample rate
* Color space

Persist all metadata in the project database.

---

# Audio Extraction

Target format

```text id="9v66rw"
PCM WAV

Mono

16 kHz

16-bit
```

Purpose

* Speech recognition
* Speaker diarization
* Waveform generation

Extract audio only once and reuse it throughout the pipeline.

---

# Waveform Generation

Generate waveform immediately after audio extraction.

Requirements

* Cached
* Reusable
* Zoom-friendly
* Timeline optimized

Store waveform separately from the original media.

---

# Thumbnail Generation

Generate thumbnails:

Default interval

```text id="iq5ghd"
Every 10 seconds
```

Preview size

```text id="epvlz7"
320 px
```

Generate additional thumbnails on demand for timeline scrubbing.

---

# Subtitle Generation

Supported formats

* SRT
* VTT
* ASS

Modes

* Khmer only
* Original only
* Bilingual

Subtitle timestamps must match aligned Khmer audio.

---

# Audio Alignment

Objective

Synchronize synthesized Khmer speech with the original timeline.

Alignment process

1. Measure original speech duration.
2. Measure synthesized speech duration.
3. Calculate timing difference.
4. Apply conservative time stretching.
5. Insert silence when required.
6. Validate synchronization.

Target synchronization

```text id="rcq8zc"
±100 milliseconds
```

---

# Audio Mixing

Supported output modes

* Khmer voice only
* Khmer voice + background audio
* Original audio only
* Original + Khmer (future)

Background audio should be attenuated when Khmer speech is active.

---

# Loudness Normalization

Target loudness

```text id="e8g4l9"
-16 LUFS
```

Prevent clipping.

Maintain consistent playback volume.

---

# Video Encoding

Preferred encoder

```text id="7v8jha"
h264_nvenc
```

Fallback

```text id="upxrf2"
libx264
```

Future

* AV1
* HEVC

Automatically detect available hardware encoders.

---

# Export Presets

Draft

* Fast
* Low bitrate

Standard

* Default quality

High Quality

* Higher bitrate
* Slower encoding

Archival

* Maximum quality
* Large file size

Presets remain configurable.

---

# Resolution Policy

Default

Preserve original resolution.

Optional exports

* 720p
* 1080p
* 1440p
* 2160p

Never upscale automatically.

---

# Frame Rate

Default

Preserve source frame rate.

Changing frame rate requires explicit user selection.

---

# Hardware Resource Management

Target system

* Intel Core i9-13900H
* RTX 4070 Laptop GPU
* 8 GB VRAM
* 32 GB RAM

Guidelines

* One GPU-intensive render at a time.
* Avoid unnecessary decoding.
* Stream media where practical.
* Release GPU resources after rendering.

---

# Temporary Files

Create temporary files for:

* Extracted audio
* Waveforms
* Subtitle files
* Mixed audio
* Preview renders
* Intermediate render outputs

Cleanup policy

* Remove after successful completion.
* Preserve after failure for diagnostics.

---

# Checkpoint Recovery

Checkpoint after

* Metadata extraction
* Audio extraction
* Waveform generation
* Speech recognition
* Translation
* TTS generation
* Audio alignment
* Subtitle generation
* Final encoding

Rendering resumes from the latest valid checkpoint.

---

# Validation

Before export completes

Verify

* Output file exists
* Container is readable
* Video stream valid
* Audio stream valid
* Subtitle stream valid
* Duration acceptable
* Synchronization within tolerance

Reject invalid outputs.

---

# Performance Targets

Audio extraction

```text id="lmgphg"
< 10 seconds per hour of video
```

Thumbnail generation

```text id="2uwt0u"
< 5 seconds
```

Waveform generation

```text id="h0zcsk"
< 10 seconds
```

Encoding speed

```text id="hf0a4s"
≥ Real-time for 1080p using NVENC
```

---

# Logging

Record

* FFmpeg version
* FFprobe version
* Command executed
* Input file
* Output file
* Encoder
* Preset
* Duration
* Exit code
* Output size

Never log sensitive configuration values.

---

# Error Handling

Detect and report

* Unsupported codec
* Corrupted media
* Missing encoder
* GPU unavailable
* Insufficient disk space
* Invalid subtitle timing
* Audio synchronization failure

Errors must include actionable messages.

---

# Testing

Unit Tests

* Command generation
* Metadata parsing
* Output validation

Integration Tests

* FFmpeg execution
* FFprobe analysis
* GPU detection

Benchmark Tests

* 720p
* 1080p
* 4K
* Long-duration videos

Regression Tests

Use a fixed media dataset to verify output consistency.

---

# Future Features

Planned enhancements

* HDR support
* Multi-track audio
* Multi-language subtitle export
* Adaptive bitrate exports
* Hardware-specific optimization profiles
* Distributed rendering

---

# Definition of Done

Rendering implementation is complete when

* FFprobe integration complete.
* Audio extraction complete.
* Waveform generation complete.
* Thumbnail generation complete.
* Audio alignment complete.
* Subtitle generation complete.
* GPU encoding complete.
* Export validation complete.
* Recovery checkpoints complete.
* Logging complete.
* Performance targets met.
* Tests passing.
* Documentation synchronized.

---

# Final Rule

Rendering must be deterministic, resumable, and hardware-aware.

Every exported video should produce consistent results from the same source media, configuration, and AI outputs.

This document is the authoritative implementation specification for all FFmpeg-based media processing and rendering in KhmerDub Studio.
