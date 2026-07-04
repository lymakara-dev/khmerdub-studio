# 02 System Architecture

> KhmerDub Studio Engineering Handbook\
> Part 2 of 16

## Purpose

This document defines the high-level architecture of KhmerDub Studio.
Every implementation must follow these boundaries.

------------------------------------------------------------------------

# Architecture Principles

-   Clean Architecture
-   Modular design
-   Dependency Injection
-   Provider abstraction
-   Event-driven processing
-   Queue-first execution
-   Local-first AI with optional cloud providers
-   Resumable jobs
-   Immutable processing stages

------------------------------------------------------------------------

# System Overview

``` text
+------------------------------------------------+
|                Electron Desktop                 |
+------------------------------------------------+
| React UI                                       |
| Queue Dashboard                                |
| Timeline Editor                                |
| Settings                                       |
+------------------------------------------------+
                 │ IPC
                 ▼
+------------------------------------------------+
|                FastAPI Backend                  |
+------------------------------------------------+
| Application Layer                              |
| Domain Layer                                   |
| Infrastructure Layer                           |
+------------------------------------------------+
                 │
                 ▼
+------------------------------------------------+
| Workers                                         |
| Queue | FFmpeg | Whisper | Translation | TTS   |
+------------------------------------------------+
                 │
                 ▼
SQLite • Local Models • Cloud APIs • FFmpeg
```

------------------------------------------------------------------------

# Layer Responsibilities

## Presentation

Owns user interaction only.

Responsibilities:

-   Pages
-   Components
-   Forms
-   Progress
-   Notifications

Never calls AI providers directly.

------------------------------------------------------------------------

## IPC Layer

Responsibilities

-   Request validation
-   Progress events
-   Cancellation
-   Streaming logs

All communication between Electron and backend flows through IPC
contracts.

------------------------------------------------------------------------

## Application Layer

Coordinates use cases.

Examples:

-   ImportVideo
-   StartQueue
-   RetryJob
-   ExportProject

Contains orchestration but no provider-specific logic.

------------------------------------------------------------------------

## Domain Layer

Contains:

-   Job
-   Project
-   Transcript
-   Translation
-   Speaker
-   VoiceProfile

No framework dependencies.

------------------------------------------------------------------------

## Infrastructure Layer

Contains adapters:

-   SQLite
-   FFmpeg
-   Ollama
-   Whisper
-   Gemini
-   ElevenLabs
-   File system

------------------------------------------------------------------------

# Module Layout

``` text
backend/
    app/
        api/
        domain/
        application/
        infrastructure/
        providers/
        workers/
        database/
        config/
```

``` text
frontend/
    src/
        app/
        components/
        pages/
        hooks/
        services/
        store/
```

------------------------------------------------------------------------

# Queue Architecture

Each job has immutable stages.

``` text
WAITING
↓
EXTRACT_AUDIO
↓
TRANSCRIBE
↓
DIARIZATION
↓
TRANSLATE
↓
GENERATE_TTS
↓
ALIGN_AUDIO
↓
RENDER
↓
EXPORT
↓
COMPLETED
```

Failures are resumable from the last successful stage.

------------------------------------------------------------------------

# Provider Pattern

Every provider implements an interface.

``` python
SpeechProvider

transcribe()

supports_language()

health_check()
```

``` python
TranslationProvider

translate()

batch_translate()

health_check()
```

``` python
TTSProvider

synthesize()

list_voices()

health_check()
```

The application never references concrete providers directly.

------------------------------------------------------------------------

# Dependency Injection

Never instantiate providers manually.

Resolve them through a provider registry.

Benefits:

-   Testability
-   Runtime switching
-   Mock implementations
-   Plugin support

------------------------------------------------------------------------

# Event Bus

Major events:

-   JobQueued
-   JobStarted
-   StageStarted
-   StageCompleted
-   ProgressUpdated
-   JobFailed
-   JobCompleted

The UI subscribes to events instead of polling.

------------------------------------------------------------------------

# Worker Model

Dedicated workers:

-   Queue Worker
-   Audio Worker
-   Speech Worker
-   Translation Worker
-   TTS Worker
-   Render Worker

Heavy processing never blocks the UI thread.

------------------------------------------------------------------------

# Data Flow

``` text
Video
 ↓
Extract Audio
 ↓
Speech Recognition
 ↓
Speaker Detection
 ↓
Translation
 ↓
Khmer Refinement
 ↓
Speech Generation
 ↓
Alignment
 ↓
Video Rendering
 ↓
Export
```

------------------------------------------------------------------------

# Configuration

Configuration sources:

1.  Environment
2.  User settings
3.  Project settings

Priority:

Project \> User \> Environment \> Defaults

------------------------------------------------------------------------

# Logging

Levels:

-   TRACE
-   DEBUG
-   INFO
-   WARNING
-   ERROR
-   CRITICAL

Every stage logs:

-   start
-   finish
-   duration
-   provider
-   retry count
-   memory usage

------------------------------------------------------------------------

# Error Strategy

Retry transient failures.

Never retry validation failures.

Persist detailed diagnostics.

Allow manual restart from any completed stage.

------------------------------------------------------------------------

# Performance Targets

-   UI remains responsive.
-   GPU memory below 8 GB.
-   One heavy inference pipeline at a time.
-   Cached transcripts and translations.
-   NVENC preferred for rendering.
-   Automatic cleanup of temporary files.

------------------------------------------------------------------------

# Plugin Architecture

Future plugins may provide:

-   Speech providers
-   Translation providers
-   TTS providers
-   Exporters
-   Importers

Each plugin registers through a manifest and implements the required
interfaces.

------------------------------------------------------------------------

# Architecture Rules

1.  UI must not call providers directly.
2.  Providers must not know about the UI.
3.  Domain must not depend on infrastructure.
4.  Workers communicate through events.
5.  Every stage must be resumable.
6.  Business logic belongs in the application layer.
7.  Configuration must not be hardcoded.
8.  Public interfaces must remain stable.

------------------------------------------------------------------------

# Review Checklist

Before merging architecture changes:

-   Boundaries preserved.
-   Interfaces documented.
-   No circular dependencies.
-   Tests updated.
-   Documentation updated.
-   Performance impact reviewed.
-   Migration strategy defined.

This architecture serves as the foundation for all subsequent
engineering documents.
