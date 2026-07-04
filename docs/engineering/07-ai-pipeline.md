# 07 AI Pipeline

> KhmerDub Studio Engineering Handbook Part 7 of 16

## Purpose

This document defines the end-to-end AI processing pipeline. Every video
follows the same deterministic sequence of stages. Each stage is
independently resumable and records its progress.

------------------------------------------------------------------------

# Pipeline Overview

``` text
Import Video
    ↓
Validate Media
    ↓
Extract Audio
    ↓
Normalize Audio
    ↓
Voice Activity Detection
    ↓
Language Detection
    ↓
Speech Recognition
    ↓
Speaker Diarization
    ↓
Gender Estimation
    ↓
Transcript Review
    ↓
Khmer Translation
    ↓
Khmer Refinement
    ↓
Voice Selection
    ↓
Khmer Speech Synthesis
    ↓
Timing Alignment
    ↓
Audio Mixing
    ↓
Video Rendering
    ↓
Quality Checks
    ↓
Export
```

------------------------------------------------------------------------

# Design Goals

-   Preserve meaning.
-   Produce natural Khmer.
-   Preserve speaker identity.
-   Match timing closely.
-   Support cloud and local providers.
-   Recover after failures.

------------------------------------------------------------------------

# Stage 1: Media Validation

Verify:

-   Supported format
-   Video duration
-   Audio track exists
-   Codec compatibility
-   Disk space

Reject corrupted files before entering the queue.

------------------------------------------------------------------------

# Stage 2: Audio Extraction

Preferred output:

-   WAV
-   Mono
-   16 kHz for speech recognition
-   48 kHz retained for final rendering

FFmpeg performs extraction.

------------------------------------------------------------------------

# Stage 3: Audio Normalization

Apply:

-   Loudness normalization
-   Noise reduction
-   Silence trimming (non-destructive)
-   Peak detection

Goal: improve transcription quality.

------------------------------------------------------------------------

# Stage 4: Voice Activity Detection

Split speech into regions.

Benefits:

-   Faster transcription
-   Better diarization
-   Reduced processing cost

------------------------------------------------------------------------

# Stage 5: Language Detection

Automatically identify spoken language.

Store:

-   Language code
-   Confidence
-   Mixed-language segments

Allow manual override.

------------------------------------------------------------------------

# Stage 6: Speech Recognition

Output:

-   Timestamped transcript
-   Confidence score
-   Word-level timing when available

Preferred providers:

Local

-   Faster-Whisper

Cloud

-   Whisper API
-   Google Speech
-   Deepgram

------------------------------------------------------------------------

# Stage 7: Speaker Diarization

Identify speakers.

Store:

-   Speaker ID
-   Start
-   End
-   Confidence

Merge consecutive segments from the same speaker.

------------------------------------------------------------------------

# Stage 8: Gender Estimation

Estimate:

-   Male
-   Female
-   Unknown

Use pitch and diarization metadata.

Users may override incorrect predictions.

------------------------------------------------------------------------

# Stage 9: Transcript Editing

Display:

-   Original text
-   Timestamps
-   Speaker
-   Confidence

Users may edit before translation.

------------------------------------------------------------------------

# Stage 10: Khmer Translation

Objectives:

-   Preserve meaning.
-   Avoid literal translation.
-   Sound natural to Cambodian listeners.
-   Preserve jokes and emotion.
-   Respect cultural context.

Translation prompt guidelines:

-   Use fluent Khmer.
-   Keep sentence length close to the original.
-   Preserve proper nouns.
-   Avoid unnecessary formal language.

------------------------------------------------------------------------

# Stage 11: Khmer Refinement

Post-process translations.

Tasks:

-   Grammar correction
-   Consistent terminology
-   Pronunciation improvements
-   Brand name preservation

Cache repeated phrases.

------------------------------------------------------------------------

# Stage 12: Voice Selection

Choose TTS voice using:

-   Estimated gender
-   Speaking style
-   User preferences
-   Project defaults

Users may assign custom voices.

------------------------------------------------------------------------

# Stage 13: Khmer Speech Synthesis

Generate audio.

Requirements:

-   Natural pronunciation
-   Stable pacing
-   Clear articulation
-   Minimal latency

Providers:

Cloud

-   ElevenLabs
-   Google Cloud TTS

Local

-   XTTS
-   Future Khmer models

------------------------------------------------------------------------

# Stage 14: Timing Alignment

Adjust generated speech.

Operations:

-   Speed matching
-   Pause insertion
-   Silence trimming
-   Segment shifting

Maintain synchronization without excessive distortion.

------------------------------------------------------------------------

# Stage 15: Audio Mixing

Produce:

-   Khmer only
-   Khmer over background music
-   Dual-language mix (future)

Normalize loudness.

Prevent clipping.

------------------------------------------------------------------------

# Stage 16: Rendering

Use FFmpeg.

Preferred:

-   NVENC on NVIDIA GPUs
-   CPU fallback

Outputs:

-   MP4
-   MOV
-   MKV

------------------------------------------------------------------------

# Stage 17: Quality Checks

Validate:

-   Audio duration
-   Missing segments
-   Empty transcript
-   Rendering success
-   Output integrity

Mark failed jobs for retry.

------------------------------------------------------------------------

# Provider Selection

Priority:

1.  Project configuration
2.  User configuration
3.  Default provider

Switch providers without changing business logic.

------------------------------------------------------------------------

# Caching Strategy

Cache:

-   Transcript
-   Translation
-   Voice synthesis
-   Provider metadata

Invalidate when inputs change.

------------------------------------------------------------------------

# Retry Policy

Retry:

-   Network failures
-   Rate limits
-   Temporary provider errors

Do not retry:

-   Invalid media
-   Unsupported codecs
-   Configuration errors

------------------------------------------------------------------------

# GPU Memory Management

Guidelines:

-   Load one large model at a time.
-   Release VRAM after each stage.
-   Avoid concurrent inference on an 8 GB GPU.
-   Keep rendering separate from speech inference when possible.

------------------------------------------------------------------------

# Observability

Track:

-   Stage duration
-   GPU utilization
-   CPU utilization
-   Memory usage
-   Provider latency
-   Queue throughput

------------------------------------------------------------------------

# Review Checklist

-   Every stage resumable
-   Progress persisted
-   Translation cached
-   Timing verified
-   Logs complete
-   Quality checks passed

This pipeline defines the reference implementation for every AI workflow
in KhmerDub Studio.
