# 05 Backend Architecture

> KhmerDub Studio Engineering Handbook Part 5 of 16

## Purpose

This document defines the backend architecture for KhmerDub Studio. The
backend is responsible for orchestration, AI providers, job execution,
persistence, and communication with the Electron desktop application.

------------------------------------------------------------------------

# Technology Stack

-   Python 3.13+
-   FastAPI
-   Pydantic v2
-   SQLAlchemy
-   Alembic
-   SQLite
-   Uvicorn
-   FFmpeg
-   Faster-Whisper
-   Pyannote
-   Ollama
-   HTTPX

------------------------------------------------------------------------

# Architectural Style

The backend follows Clean Architecture.

``` text
Presentation
    ↓
Application
    ↓
Domain
    ↓
Infrastructure
```

Dependencies always point inward.

------------------------------------------------------------------------

# Folder Layout

``` text
backend/
└── app/
    ├── api/
    ├── application/
    │   ├── commands/
    │   ├── queries/
    │   └── services/
    ├── domain/
    │   ├── entities/
    │   ├── value_objects/
    │   ├── repositories/
    │   └── events/
    ├── infrastructure/
    │   ├── database/
    │   ├── ffmpeg/
    │   ├── filesystem/
    │   ├── providers/
    │   └── logging/
    ├── workers/
    ├── config/
    └── main.py
```

------------------------------------------------------------------------

# Core Responsibilities

The backend must:

-   Manage projects
-   Manage queue execution
-   Execute AI pipelines
-   Persist job state
-   Expose APIs
-   Stream progress events
-   Recover unfinished jobs

------------------------------------------------------------------------

# Domain Layer

Contains only business concepts.

Entities include:

-   Project
-   Job
-   Transcript
-   Translation
-   Speaker
-   VoiceProfile
-   RenderTask

Domain code must not import FastAPI, SQLAlchemy, or Electron APIs.

------------------------------------------------------------------------

# Application Layer

Coordinates use cases.

Examples:

-   CreateProject
-   ImportVideo
-   StartQueue
-   PauseQueue
-   RetryJob
-   ExportVideo

Application services orchestrate work but never perform AI inference
directly.

------------------------------------------------------------------------

# Infrastructure Layer

Contains implementations for:

-   SQLite repositories
-   FFmpeg
-   Whisper
-   Ollama
-   Gemini
-   ElevenLabs
-   Local file storage
-   Logging

All external integrations remain isolated here.

------------------------------------------------------------------------

# Repository Pattern

Every aggregate exposes an interface.

Example:

``` python
class JobRepository:
    def save(self, job): ...
    def get(self, job_id): ...
    def list_waiting(self): ...
```

Infrastructure implements the interface using SQLAlchemy.

------------------------------------------------------------------------

# Dependency Injection

All dependencies are resolved through a container.

Never instantiate providers directly inside business logic.

Example flow:

``` text
Use Case
   ↓
Provider Registry
   ↓
Speech Provider
```

------------------------------------------------------------------------

# Provider Registry

The registry resolves implementations at runtime.

Interfaces:

-   SpeechProvider
-   TranslationProvider
-   TTSProvider
-   RenderProvider

Cloud and local providers are interchangeable.

------------------------------------------------------------------------

# Queue Worker

Only one heavy AI pipeline runs at a time by default.

Stages:

1.  Extract Audio
2.  Transcribe
3.  Diarization
4.  Translate
5.  Khmer Refinement
6.  Generate Speech
7.  Audio Alignment
8.  Render
9.  Export

Each stage commits progress to SQLite.

------------------------------------------------------------------------

# Background Workers

Dedicated workers:

-   Queue Worker
-   Audio Worker
-   Speech Worker
-   Translation Worker
-   TTS Worker
-   Render Worker
-   Cleanup Worker

Workers communicate through events.

------------------------------------------------------------------------

# Event System

Important events:

-   JobQueued
-   JobStarted
-   StageStarted
-   StageCompleted
-   StageFailed
-   JobCompleted
-   JobCancelled

The UI subscribes to these events for live updates.

------------------------------------------------------------------------

# Database

SQLite stores:

-   Projects
-   Jobs
-   Settings
-   Queue
-   Logs
-   Cached transcripts
-   Cached translations

Large media remains on disk.

------------------------------------------------------------------------

# Configuration

Priority:

1.  Project settings
2.  User settings
3.  Environment
4.  Defaults

All configuration is validated using Pydantic.

------------------------------------------------------------------------

# Logging

Structured JSON logs.

Required fields:

-   Timestamp
-   Job ID
-   Stage
-   Provider
-   Duration
-   Severity
-   Message

------------------------------------------------------------------------

# Error Hierarchy

BaseError ├── ValidationError ├── ProviderError ├── QueueError ├──
RenderingError ├── StorageError └── ConfigurationError

Every exception includes an actionable message and diagnostic context.

------------------------------------------------------------------------

# API Design

FastAPI endpoints expose:

-   Project management
-   Queue control
-   Settings
-   Health checks
-   Progress streams

Use versioned routes:

``` text
/api/v1/
```

------------------------------------------------------------------------

# IPC Integration

Electron communicates through a thin IPC bridge.

The backend never depends on Electron.

------------------------------------------------------------------------

# Performance Guidelines

-   Lazy-load AI models.
-   Cache provider responses.
-   Stream large files.
-   Avoid loading entire videos into memory.
-   Release GPU memory after each stage.
-   Use NVENC for rendering when available.

------------------------------------------------------------------------

# Testing Strategy

Required:

-   Unit tests for domain logic
-   Integration tests for repositories
-   Mock provider tests
-   End-to-end queue tests

------------------------------------------------------------------------

# Scalability

Future enhancements:

-   Multiple GPU support
-   Distributed workers
-   Remote rendering
-   Plugin providers
-   Shared model cache

------------------------------------------------------------------------

# Review Checklist

-   Clean Architecture preserved
-   Domain independent
-   Interfaces respected
-   Dependencies injected
-   Logging complete
-   Tests added
-   Documentation updated

This document is the implementation blueprint for all backend
development.
