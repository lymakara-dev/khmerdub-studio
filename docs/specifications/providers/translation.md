# docs/specifications/providers/translation.md

# Translation Provider Specification

Version: 1.0

Status: Active

Owner: AI Platform Team

---

# Purpose

This document defines the translation provider architecture used by KhmerDub Studio.

The translation system converts transcripts from any supported language into fluent, natural Khmer while preserving meaning, timing, speaker identity, and context.

The design must support both cloud APIs and locally hosted models without changing business logic.

---

# Goals

The translation system must:

* Produce natural Khmer.
* Preserve meaning.
* Preserve timestamps.
* Preserve speaker order.
* Preserve technical terminology.
* Support batch processing.
* Support streaming providers.
* Support offline execution.
* Support cloud execution.
* Resume interrupted jobs.
* Cache repeated translations.

---

# Supported Translation Modes

## Cloud Providers

Supported providers:

* Gemini
* OpenAI
* Google Cloud Translation
* DeepL (future)
* Azure Translator (future)

---

## Local Providers

Supported providers:

* Ollama
* llama.cpp (future)
* vLLM (future)

---

# Provider Architecture

```text id="9td8me"
Translation Service
        │
        ▼
Translation Provider Interface
        │
 ┌──────┼──────────────┐
 ▼      ▼              ▼
Gemini  OpenAI      Ollama
```

Business logic communicates only with the interface.

---

# Provider Interface

Every translation provider must implement:

```python id="z9rfwk"
class TranslationProvider:

    async def initialize()

    async def translate()

    async def translate_batch()

    async def health_check()

    async def list_models()

    async def shutdown()
```

No provider-specific logic belongs outside the provider implementation.

---

# Translation Request

Input Model

```json id="ytl7di"
{
    "source_language": "en",
    "target_language": "km",
    "segments": [],
    "provider": "ollama",
    "model": "qwen3:14b"
}
```

---

# Translation Response

```json id="kpbrjc"
{
    "provider": "ollama",
    "model": "qwen3:14b",
    "segments": [],
    "duration_ms": 5200
}
```

---

# Translation Unit

Each segment contains

```json id="grn5h2"
{
    "segment_id": "...",
    "speaker_id": "...",
    "start_ms": 1000,
    "end_ms": 3200,
    "source_text": "...",
    "translated_text": "..."
}
```

Segments must remain in order.

---

# Translation Workflow

```text id="djlwm4"
Transcript

↓

Validation

↓

Batch Builder

↓

Provider

↓

Khmer Refinement

↓

Validation

↓

Database

↓

Cache
```

---

# Batch Translation

Never send one sentence at a time.

Recommended batch size

* 10 to 30 segments

Maximum tokens depend on provider capabilities.

---

# Context Window

Provide previous dialogue when possible.

Recommended

```text id="ixfygd"
Previous 3 segments

Current batch

Next 2 segments
```

Improves translation quality.

---

# Prompt Strategy

Every provider uses the standardized prompt library.

Reference

```text id="gjlwm7"
docs/engineering/17-ai-prompt-library.md
```

Never hardcode prompts inside business logic.

---

# Translation Rules

Always

* Preserve meaning.
* Preserve names.
* Preserve numbers.
* Preserve dates.
* Preserve URLs.
* Preserve programming terms.
* Preserve timestamps.

Never

* Invent dialogue.
* Remove dialogue.
* Reorder dialogue.
* Translate file names.
* Translate URLs.

---

# Khmer Style Rules

Preferred output

* Natural Cambodian Khmer
* Modern vocabulary
* Clear pronunciation
* Conversational style

Avoid

* Literal translation
* Machine-like wording
* Repetitive phrases
* Unnecessary English words

---

# Terminology

Maintain glossary support.

Example

```text id="jlwmx3"
Artificial Intelligence

↓

បញ្ញាសិប្បនិម្មិត
```

Glossary overrides model output when configured.

---

# Speaker Awareness

Input includes

```text id="jlwm11"
Speaker

Gender

Language
```

Translation should preserve conversational flow between speakers.

---

# Quality Validation

After translation verify

* Empty output
* Missing segments
* Timestamp mismatch
* Hallucinations
* Excessively long sentences
* Invalid Unicode

Reject invalid results.

---

# Retry Strategy

Retry

* timeout
* network error
* rate limit
* temporary provider failure

Never retry

* invalid request
* invalid prompt
* unsupported language

Maximum retries

```text id="jlwm12"
3
```

---

# Provider Selection

Priority

1.

User selected provider

2.

Project default

3.

Global default

4.

Automatic fallback

---

# Automatic Fallback

Example

```text id="jlwm13"
Gemini unavailable

↓

OpenAI

↓

Ollama
```

Never lose translation work because one provider fails.

---

# Local Models

Recommended

```text id="jlwm14"
qwen3:14b

gemma3

mistral
```

Model selection is configurable.

---

# Cloud Models

Recommended

Gemini

```text id="jlwm15"
gemini-2.5-pro
```

OpenAI

Latest supported production model.

Never hardcode model versions.

---

# Caching

Cache key

```text id="jlwm16"
Provider

Model

Prompt Version

Source Text Hash

Glossary Version
```

Changing any value invalidates cache.

---

# Performance Targets

Average latency

Cloud

```text id="jlwm17"
<3 seconds
```

Local

```text id="jlwm18"
<10 seconds
```

Batch throughput

```text id="jlwm19"
>100 segments/minute
```

---

# Resource Limits

Local translation

Maximum

```text id="jlwm20"
1 active model
```

Release VRAM immediately after batch completion.

---

# Logging

Record

* Provider
* Model
* Batch size
* Token count
* Latency
* Retry count
* Cache hit
* Cache miss

Never log API keys.

---

# Error Codes

```text id="jlwm21"
TRANSLATION_FAILED

MODEL_NOT_FOUND

PROVIDER_OFFLINE

INVALID_LANGUAGE

PROMPT_ERROR

TOKEN_LIMIT

TIMEOUT

CACHE_ERROR
```

---

# Health Check

Every provider reports

* Status
* Available models
* Version
* Average latency
* Last successful request

Health checks must not consume significant resources.

---

# Testing

Required

Unit Tests

* Provider initialization
* Prompt generation
* Cache
* Retry

Integration Tests

* Gemini
* OpenAI
* Ollama

Benchmark Tests

* Translation quality
* Speed
* Memory usage

Regression Tests

* Standard translation dataset

---

# Future Features

Planned support

* Translation memory
* Custom glossary editor
* Domain-specific terminology
* Human review workflow
* Multiple Khmer writing styles
* Translation confidence scoring

---

# Definition of Done

Translation implementation is complete when

* Provider interface implemented.
* Cloud providers supported.
* Local providers supported.
* Prompt library integrated.
* Batch translation implemented.
* Cache implemented.
* Retry policy implemented.
* Automatic fallback implemented.
* Logging implemented.
* Health checks implemented.
* Tests passing.
* Documentation synchronized.

---

# Final Rule

Business logic must never depend on a specific AI provider.

Every translation provider must be replaceable without modifying the translation pipeline.

This document is the authoritative implementation specification for translation providers in KhmerDub Studio.
