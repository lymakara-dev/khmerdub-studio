# 04 Coding Standards

> KhmerDub Studio Engineering Handbook Part 4 of 16

## Purpose

This document defines mandatory coding standards for every contributor.
Consistency is more important than individual preference.

------------------------------------------------------------------------

# General Principles

-   Write readable code first.
-   Prefer explicit behavior over clever implementations.
-   Keep functions focused on a single responsibility.
-   Favor composition over inheritance.
-   Remove dead code instead of commenting it out.
-   Keep business logic independent from frameworks.

------------------------------------------------------------------------

# Code Quality

Every change must:

-   Pass formatting.
-   Pass linting.
-   Pass tests.
-   Include logging where appropriate.
-   Include documentation when public APIs change.

------------------------------------------------------------------------

# Python Standards

## Style

-   Follow PEP 8.
-   Use type hints everywhere.
-   Use dataclasses or Pydantic models where appropriate.
-   Prefer pathlib over string paths.

Example:

``` python
from pathlib import Path

output_dir = Path("temp") / "audio"
```

## Functions

-   Maximum 50 logical lines.
-   Maximum 5 parameters.
-   Return early to reduce nesting.

## Exceptions

Catch only expected exceptions.

Never use:

``` python
except:
    pass
```

Always log failures with context.

------------------------------------------------------------------------

# TypeScript Standards

-   Enable strict mode.
-   Avoid `any`.
-   Prefer interfaces for contracts.
-   Prefer readonly where possible.

Example:

``` ts
interface QueueJob {
  readonly id: string;
  readonly status: JobStatus;
}
```

------------------------------------------------------------------------

# React Standards

-   Functional components only.
-   One component per file.
-   Keep presentation separate from business logic.
-   Move complex state into feature hooks or stores.

Preferred structure:

``` text
Feature
├── Component.tsx
├── hooks.ts
├── types.ts
└── service.ts
```

------------------------------------------------------------------------

# FastAPI Standards

-   One router per feature.
-   Validate every request.
-   Return consistent response models.
-   Do not expose internal exceptions.

------------------------------------------------------------------------

# Logging

Every worker should log:

-   Job ID
-   Stage
-   Duration
-   Provider
-   Retry count
-   Memory usage (when relevant)

Never log:

-   API keys
-   Secrets
-   Tokens
-   User credentials

------------------------------------------------------------------------

# Error Handling

Classify errors:

-   Validation
-   Network
-   Provider
-   Rendering
-   Storage
-   Unknown

Surface actionable messages to users.

Store detailed diagnostics in logs.

------------------------------------------------------------------------

# Documentation

Public classes and functions require docstrings.

Example:

``` python
def transcribe(video_path: str) -> Transcript:
    \"\"\"Transcribe the supplied video into timestamped text.\"\"\"
```

------------------------------------------------------------------------

# Testing

Minimum expectations:

-   Unit tests for business logic.
-   Integration tests for providers.
-   End-to-end tests for critical workflows.

Mock external APIs.

------------------------------------------------------------------------

# Performance

Avoid:

-   Blocking UI thread.
-   Loading unnecessary models.
-   Repeated disk reads.
-   Duplicate translations.

Cache expensive operations.

------------------------------------------------------------------------

# Security

-   Validate all file paths.
-   Sanitize filenames.
-   Validate uploaded media.
-   Store secrets in environment variables.
-   Never trust provider responses.

------------------------------------------------------------------------

# Code Review Checklist

-   Naming is consistent.
-   Function length acceptable.
-   No duplicated logic.
-   Proper error handling.
-   Logging added.
-   Tests added.
-   Documentation updated.
-   Performance considered.
-   Security reviewed.

------------------------------------------------------------------------

# Definition of Ready

Before implementation:

-   Requirements understood.
-   Architecture documented.
-   Dependencies identified.
-   Tests planned.

------------------------------------------------------------------------

# Definition of Done

A change is complete only when:

-   Code builds successfully.
-   Tests pass.
-   Documentation updated.
-   Review approved.
-   No known regressions.
-   Feature behaves as specified.

These standards apply to every module in KhmerDub Studio.
