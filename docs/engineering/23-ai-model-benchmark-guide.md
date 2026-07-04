# 23 AI Model Benchmark Guide

> KhmerDub Studio Engineering Handbook Part 23 (Extended)

## Purpose

This guide recommends AI models for every stage of the KhmerDub Studio
pipeline. Recommendations prioritize quality, latency, cost, and
compatibility with the target development machine.

------------------------------------------------------------------------

# Target Hardware

  Component   Specification
  ----------- ------------------------
  CPU         Intel Core i9-13900H
  GPU         NVIDIA RTX 4070 Laptop
  VRAM        8 GB
  RAM         32 GB
  Storage     1 TB NVMe SSD

Design the application so a single heavy inference pipeline runs at a
time.

------------------------------------------------------------------------

# Model Selection Principles

-   Prefer local execution when quality is comparable.
-   Fall back to cloud services when local quality is insufficient.
-   Keep providers interchangeable.
-   Cache expensive results.
-   Measure latency continuously.

------------------------------------------------------------------------

# Speech Recognition

  --------------------------------------------------------------------------
  Provider           Mode        Quality          Speed         Notes
  ------------------ ----------- ---------------- ------------- ------------
  Faster-Whisper     Local       Excellent        High          Default
  Large-v3                                                      local engine

  Whisper API        Cloud       Excellent        High          Reliable
                                                                fallback

  Deepgram           Cloud       Excellent        Very High     Good
                                                                streaming
                                                                support

  Google Speech      Cloud       Very Good        High          Enterprise
                                                                option
  --------------------------------------------------------------------------

Recommendation:

-   Default: Faster-Whisper
-   Fallback: Whisper API

------------------------------------------------------------------------

# Translation

  Provider          Mode    Quality     Notes
  ----------------- ------- ----------- --------------------------
  Gemini            Cloud   Excellent   Primary cloud translator
  OpenAI            Cloud   Excellent   Strong reasoning
  Ollama + Qwen 3   Local   Very Good   Recommended local model
  Ollama + Gemma    Local   Good        Lightweight option

Recommended local model:

-   Qwen 3 14B (quantized)
-   Fall back to smaller models if memory is limited.

------------------------------------------------------------------------

# Khmer Refinement

Recommended:

-   Gemini
-   OpenAI
-   Qwen 3

Tasks:

-   Improve fluency
-   Preserve terminology
-   Normalize grammar

------------------------------------------------------------------------

# Speaker Diarization

Recommended:

-   Pyannote

Future:

-   NVIDIA NeMo

------------------------------------------------------------------------

# Language Detection

Preferred:

-   Whisper language detection

Fallback:

-   fastText

------------------------------------------------------------------------

# Text-to-Speech

Cloud:

-   ElevenLabs
-   Google Cloud TTS

Local:

-   XTTS
-   Future Khmer-specific models

Design the application so voices can be replaced without changing
business logic.

------------------------------------------------------------------------

# Recommended Ollama Models

  Model       Use Case
  ----------- -------------------------
  qwen3:14b   Translation
  gemma3      Refinement
  mistral     Lightweight fallback
  llama3      General experimentation

Keep model names configurable.

------------------------------------------------------------------------

# VRAM Guidelines

  VRAM    Recommendation
  ------- ------------------------------
  8 GB    One large model at a time
  12 GB   Limited concurrent inference
  24 GB   Multiple pipelines possible

Release GPU memory immediately after each heavy stage.

------------------------------------------------------------------------

# CPU Guidelines

Use CPU workers for:

-   FFmpeg metadata
-   Thumbnail generation
-   Waveforms
-   File validation

Reserve GPU for inference and rendering.

------------------------------------------------------------------------

# Caching Strategy

Cache:

-   Transcript
-   Translation
-   TTS output
-   Model metadata

Invalidate when:

-   Prompt changes
-   Provider changes
-   Model version changes

------------------------------------------------------------------------

# Benchmark Metrics

Track:

-   Latency
-   Tokens per second
-   GPU utilization
-   VRAM usage
-   Accuracy
-   Queue throughput

Persist benchmark history.

------------------------------------------------------------------------

# Provider Selection Matrix

Priority:

1.  User override
2.  Project settings
3.  Local provider
4.  Cloud fallback

------------------------------------------------------------------------

# Benchmark Dataset

Maintain sample videos including:

-   Single speaker
-   Multiple speakers
-   Noisy recordings
-   Educational content
-   Interviews
-   Podcasts

Use the same dataset across releases.

------------------------------------------------------------------------

# Future Models

Monitor:

-   New Whisper releases
-   Khmer TTS models
-   Qwen updates
-   Gemma updates
-   NVIDIA speech models

Evaluate before adoption.

------------------------------------------------------------------------

# Review Checklist

-   Model documented
-   Hardware compatible
-   Benchmarked
-   Fallback defined
-   Prompt version tracked
-   Cache policy defined

This guide provides the reference model selection strategy for KhmerDub
Studio and should be updated whenever new providers or local models are
adopted.
