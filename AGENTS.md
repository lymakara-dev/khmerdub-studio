# AGENTS.md

# KhmerDub Studio AI Coding Agent Guide

Version: 1.0

Status: Active

---

# Purpose

This document defines how AI coding agents must work within the KhmerDub Studio repository.

It is the operational guide for implementation.

It does not define architecture.

Architecture is defined by the Engineering Handbook.

---

# Read Order

Before writing or modifying any code, read the following documents in order:

1. IMPLEMENTATION_SPEC.md
2. ENGINEERING.md
3. ARCHITECTURE_DECISIONS.md
4. ROADMAP.md
5. Relevant engineering documents in `docs/engineering/`

Never skip this process.

---

# Primary Objective

Build KhmerDub Studio as a production-quality desktop application for AI-powered video translation and Khmer dubbing.

Every implementation should improve the project while preserving architecture, maintainability, and stability.

---

# General Rules

Always:

* Follow Clean Architecture.
* Build one phase at a time.
* Keep implementations modular.
* Prefer composition over duplication.
* Keep files focused.
* Write strongly typed code.
* Handle errors explicitly.
* Add logging for important operations.
* Update documentation when architecture changes.

Never:

* Invent undocumented architecture.
* Skip validation.
* Ignore existing interfaces.
* Introduce hidden dependencies.
* Leave unfinished placeholder implementations.
* Remove existing functionality without approval.

---

# Scope Rules

Implement only the requested scope.

Do not implement future roadmap items.

Do not perform unrelated refactoring unless requested.

Do not modify files outside the requested feature without a clear reason.

---

# Technology Stack

Frontend

* Electron
* React
* TypeScript
* Vite
* Tailwind CSS
* shadcn/ui
* Zustand
* TanStack Query

Backend

* Python
* FastAPI
* SQLAlchemy
* Alembic
* SQLite

Media

* FFmpeg
* FFprobe

AI

* Faster-Whisper
* Ollama
* Pyannote
* XTTS

Cloud Providers

* Gemini
* OpenAI
* Google Speech
* ElevenLabs

Do not replace technologies unless an Architecture Decision Record approves the change.

---

# Architecture Rules

Follow Clean Architecture.

Dependencies always point inward.

Presentation must not contain business logic.

Business logic must not depend on frameworks.

Infrastructure must remain replaceable.

Every provider must implement documented interfaces.

---

# Folder Ownership

Frontend owns:

* UI
* Routing
* Components
* State
* Desktop interactions

Backend owns:

* Database
* Queue
* AI
* Rendering
* Providers
* Business logic

Shared contracts belong in the documented shared interfaces.

Do not mix responsibilities.

---

# Code Quality

Write code that is:

* Readable
* Predictable
* Modular
* Testable
* Maintainable

Avoid:

* Deep nesting
* Long functions
* Duplicate logic
* Global mutable state
* Magic numbers
* Hardcoded configuration

---

# Error Handling

Every public operation must:

* Validate inputs.
* Return structured errors.
* Log failures.
* Preserve diagnostic information.

Never swallow exceptions silently.

---

# Logging

Log:

* Queue events
* Provider selection
* Rendering
* AI stages
* Errors
* Retries
* Performance metrics

Never log:

* API keys
* Secrets
* Tokens
* Sensitive user information

---

# Documentation Rules

If architecture changes:

Update:

* ENGINEERING.md when required
* IMPLEMENTATION_SPEC.md
* ROADMAP.md
* ARCHITECTURE_DECISIONS.md
* Relevant engineering documents

Do not leave documentation outdated.

---

# Testing Requirements

Every new feature requires appropriate tests.

When applicable, add:

* Unit tests
* Integration tests
* End-to-end tests

A feature is not complete if it cannot be reasonably verified.

---

# Git Workflow

Keep commits:

* Small
* Focused
* Descriptive

One feature per commit whenever practical.

Do not mix unrelated changes.

---

# Performance Rules

Target hardware:

* Intel Core i9-13900H
* NVIDIA RTX 4070 Laptop GPU
* 8 GB VRAM
* 32 GB RAM

Optimize for this environment.

Guidelines:

* Load only one large AI model at a time.
* Release GPU memory promptly.
* Stream large media files.
* Cache reusable results.
* Avoid unnecessary transcoding.

---

# AI Provider Rules

Support two execution modes:

Local

* Ollama
* Faster-Whisper
* XTTS
* Pyannote

Cloud

* Gemini
* OpenAI
* Google
* ElevenLabs

Providers must be interchangeable.

Never hardcode provider-specific logic into business workflows.

---

# Queue Rules

The queue system is authoritative.

Every stage must:

* Persist progress
* Support retry
* Support cancellation
* Support recovery
* Resume from checkpoints

---

# Completion Checklist

Before finishing any task:

* Code builds successfully.
* Lint passes.
* Tests pass or are updated.
* Logging implemented.
* Errors handled.
* Documentation updated if needed.
* ROADMAP.md updated when a milestone changes.
* No TODO placeholders remain.
* No hardcoded configuration values remain.

---

# When to Stop

Stop implementation and ask for guidance if:

* Documentation conflicts.
* Requirements are ambiguous.
* Architecture must change.
* A dependency must be replaced.
* Security implications are unclear.
* The requested change affects multiple completed phases.

Do not guess.

---

# Expected Response Format

After completing work, provide:

## Summary

Brief description of completed work.

## Files Changed

List every modified file.

## Tests

Describe tests added or executed.

## Notes

Important implementation details.

## Remaining Work

Identify the next logical task according to IMPLEMENTATION_SPEC.md.

---

# Final Rule

The repository documentation is the source of truth.

When documentation and assumptions differ, follow the documentation.

If documentation is incomplete or contradictory, stop implementation and request clarification instead of inventing behavior.
