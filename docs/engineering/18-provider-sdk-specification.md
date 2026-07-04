# 18 Provider SDK Specification

> KhmerDub Studio Engineering Handbook Part 18 (Extended)

## Purpose

This document specifies the Software Development Kit (SDK) used to
integrate AI providers into KhmerDub Studio. Every provider, whether
built-in or third-party, must implement the interfaces defined here.

------------------------------------------------------------------------

# Design Goals

-   Stable interfaces
-   Hot-swappable providers
-   Testability
-   Version compatibility
-   Runtime discovery
-   Strong typing

------------------------------------------------------------------------

# Provider Types

Supported provider categories:

-   Speech Recognition
-   Translation
-   Text-to-Speech
-   Speaker Diarization
-   Language Detection
-   Rendering (future)

Each provider belongs to exactly one category.

------------------------------------------------------------------------

# SDK Structure

``` text
provider_sdk/
├── interfaces/
├── models/
├── exceptions/
├── registry/
├── health/
└── version.py
```

------------------------------------------------------------------------

# Base Provider

Every provider must implement:

``` python
class BaseProvider:
    id: str
    name: str
    version: str

    async def initialize(self): ...
    async def health_check(self): ...
    async def shutdown(self): ...
```

Initialization must be idempotent.

------------------------------------------------------------------------

# Speech Provider

Required methods:

-   transcribe()
-   transcribe_stream()
-   cancel_job()

Output:

-   transcript
-   timestamps
-   confidence
-   detected_language

------------------------------------------------------------------------

# Translation Provider

Required methods:

-   translate()
-   translate_batch()

Options:

-   glossary
-   temperature
-   max_tokens
-   preserve_formatting

------------------------------------------------------------------------

# TTS Provider

Required methods:

-   list_voices()
-   synthesize()
-   preview()

Output:

-   audio file
-   duration
-   sample rate
-   metadata

------------------------------------------------------------------------

# Diarization Provider

Return:

-   speaker id
-   start
-   end
-   confidence
-   estimated gender

------------------------------------------------------------------------

# Provider Manifest

Every provider ships with:

``` yaml
id: ollama
name: Ollama
version: 1.0.0
sdk_version: 1
category: translation
entry_point: provider.py
```

------------------------------------------------------------------------

# Capability Model

Providers declare:

-   streaming
-   batching
-   supported languages
-   max input length
-   gpu acceleration
-   offline support

The registry filters incompatible providers.

------------------------------------------------------------------------

# Registry Lifecycle

1.  Discover manifests
2.  Validate SDK version
3.  Load provider
4.  Initialize
5.  Run health check
6.  Register
7.  Expose capabilities

------------------------------------------------------------------------

# Configuration

Every provider accepts:

-   timeout
-   retry count
-   concurrency
-   cache enabled
-   priority

Configuration is immutable during active jobs.

------------------------------------------------------------------------

# Exceptions

Common exceptions:

-   ProviderError
-   AuthenticationError
-   RateLimitError
-   InvalidRequestError
-   ModelUnavailableError
-   TimeoutError

Errors should include machine-readable codes.

------------------------------------------------------------------------

# Health Checks

Return:

-   status
-   latency
-   provider version
-   available models
-   warnings

Health checks must not modify provider state.

------------------------------------------------------------------------

# Logging

Log:

-   initialization
-   shutdown
-   request latency
-   retries
-   model selected
-   token usage (if applicable)

Never log credentials.

------------------------------------------------------------------------

# Version Compatibility

SDK uses semantic versioning.

Rules:

-   Major: breaking changes
-   Minor: new optional features
-   Patch: fixes only

Providers declare supported SDK versions.

------------------------------------------------------------------------

# Testing Requirements

Each provider must include:

-   Unit tests
-   Mock provider
-   Integration tests
-   Health check tests
-   Failure recovery tests

------------------------------------------------------------------------

# Packaging

A provider package contains:

``` text
provider/
├── provider.py
├── manifest.yaml
├── requirements.txt
├── README.md
└── tests/
```

------------------------------------------------------------------------

# Review Checklist

-   Interface implemented
-   Manifest valid
-   Health checks pass
-   Typed models used
-   Logging complete
-   Tests included
-   Documentation updated

This SDK specification enables consistent integration of built-in and
third-party AI providers without changing the core application.
