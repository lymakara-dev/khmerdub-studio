# 03 Project Structure

> KhmerDub Studio Engineering Handbook Part 3 of 16

## Purpose

This document defines the canonical repository layout. Every new file
must have a clear home. Avoid creating folders without updating this
document.

------------------------------------------------------------------------

# Repository Layout

``` text
khmerdub-studio/
├── assets/
├── backend/
├── cache/
├── docs/
├── frontend/
├── logs/
├── models/
├── scripts/
├── temp/
├── tests/
├── ENGINEERING.md
├── ROADMAP.md
├── README.md
└── LICENSE
```

------------------------------------------------------------------------

# Backend

``` text
backend/
├── app/
│   ├── api/
│   ├── application/
│   ├── domain/
│   ├── infrastructure/
│   ├── providers/
│   ├── workers/
│   ├── database/
│   ├── events/
│   ├── schemas/
│   ├── services/
│   └── config/
├── migrations/
├── tests/
└── requirements.txt
```

Rules:

-   `domain` contains business entities only.
-   `application` contains use cases.
-   `providers` implement AI integrations.
-   `workers` execute long-running jobs.
-   `infrastructure` contains external adapters.
-   `api` exposes HTTP and IPC endpoints.

------------------------------------------------------------------------

# Frontend

``` text
frontend/
├── src/
│   ├── app/
│   ├── pages/
│   ├── components/
│   ├── features/
│   ├── hooks/
│   ├── services/
│   ├── store/
│   ├── styles/
│   ├── types/
│   └── utils/
├── electron/
├── public/
└── package.json
```

Rules:

-   Components remain presentational.
-   Business logic belongs in feature modules.
-   Shared utilities stay framework-agnostic.

------------------------------------------------------------------------

# Documentation

``` text
docs/
├── architecture/
├── api/
├── design/
├── engineering/
├── pipeline/
├── research/
└── decisions/
```

Store architecture decision records in `docs/decisions`.

------------------------------------------------------------------------

# Assets

``` text
assets/
├── icons/
├── images/
├── fonts/
└── branding/
```

Do not store generated output here.

------------------------------------------------------------------------

# Models

``` text
models/
├── whisper/
├── ollama/
├── tts/
└── cache/
```

Large models are excluded from Git.

------------------------------------------------------------------------

# Cache

Purpose:

-   Transcript cache
-   Translation cache
-   Temporary embeddings
-   Provider responses

Cache must be disposable.

------------------------------------------------------------------------

# Temp

Contains:

-   Extracted audio
-   Intermediate video
-   Waveforms
-   Render fragments

Automatically cleaned after successful export.

------------------------------------------------------------------------

# Logs

``` text
logs/
├── application/
├── workers/
├── rendering/
└── providers/
```

Rotate logs automatically.

------------------------------------------------------------------------

# Scripts

``` text
scripts/
├── install.sh
├── dev.sh
├── lint.sh
├── test.sh
├── package.sh
└── release.sh
```

Scripts should be idempotent.

------------------------------------------------------------------------

# Tests

``` text
tests/
├── unit/
├── integration/
├── e2e/
└── fixtures/
```

Every major feature requires unit and integration coverage.

------------------------------------------------------------------------

# Naming Conventions

Directories:

-   lowercase
-   kebab-case

Files:

-   kebab-case

Python:

-   snake_case

TypeScript:

-   PascalCase for components
-   camelCase for variables
-   UPPER_SNAKE_CASE for constants

------------------------------------------------------------------------

# Imports

Prefer absolute imports.

Avoid deep relative paths such as:

``` text
../../../../service
```

Use path aliases.

------------------------------------------------------------------------

# Configuration Files

``` text
.env.example
pyproject.toml
package.json
tsconfig.json
vite.config.ts
electron-builder.yml
```

Never commit secrets.

------------------------------------------------------------------------

# Git Branches

``` text
main
develop
feature/*
fix/*
release/*
hotfix/*
```

Merge only through reviewed pull requests.

------------------------------------------------------------------------

# Commit Format

Examples:

``` text
feat(queue): add retry worker

fix(tts): resolve audio alignment

docs(api): update provider contract
```

------------------------------------------------------------------------

# File Size Guidelines

-   Components: under 300 lines
-   Services: under 500 lines
-   Workers: under 500 lines
-   Split large modules.

------------------------------------------------------------------------

# Dependency Rules

Allowed:

UI → Application → Domain

Infrastructure depends on Domain interfaces.

Forbidden:

Domain → UI

Domain → Electron

Domain → FastAPI

UI → Database

------------------------------------------------------------------------

# Review Checklist

-   Correct folder
-   Correct naming
-   Tests added
-   Documentation updated
-   No circular imports
-   No duplicated logic
-   No hardcoded paths

This structure is mandatory for every contribution.
