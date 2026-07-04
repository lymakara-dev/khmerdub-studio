# ENGINEERING.md

# KhmerDub Studio Engineering Handbook

Version: 1.0

Status: Active

---

# Purpose

This document is the engineering constitution for KhmerDub Studio.

It defines the engineering rules that every contributor, AI coding agent, and developer must follow.

This document does not replace the detailed engineering handbook.

Instead, it serves as the entry point for the entire project.

Every implementation must follow the rules defined here.

---

# Development Workflow

Every implementation session must begin by reading the following documents in order.

1. IMPLEMENTATION_SPEC.md

2. ENGINEERING.md

3. Relevant engineering documents

Never skip this process.

---

# Engineering Documents

The engineering handbook is located in:

```text
docs/engineering/
```

Documents:

```text
01 Project Vision

02 System Architecture

03 Project Structure

04 Coding Standards

05 Backend Architecture

06 Frontend Architecture

07 AI Pipeline

08 Provider System

09 Video Processing

10 Queue System

11 Database Design

12 Electron IPC

13 UI/UX Guidelines

14 Testing Strategy

15 Security & Performance

16 Deployment & Roadmap

17 AI Prompt Library

18 Provider SDK Specification

19 Database ERD & Schema Specification

20 API & IPC Specification

21 UI Component Specification

22 FFmpeg Cookbook

23 AI Model Benchmark Guide
```

---

# Source of Truth

Priority order:

1. IMPLEMENTATION_SPEC.md

2. ENGINEERING.md

3. Engineering Handbook

4. README.md

If documents conflict, stop implementation and report the conflict instead of guessing.

Never silently change architecture.

---

# Engineering Principles

Every feature must be:

* Modular
* Testable
* Maintainable
* Typed
* Documented
* Observable

Avoid unnecessary complexity.

Prefer simple, predictable solutions.

---

# Architecture Rules

Always follow Clean Architecture.

Dependencies must point inward.

Business logic must remain independent of frameworks.

The UI must never call AI providers directly.

Providers must never depend on the UI.

Workers communicate only through defined interfaces and events.

---

# Coding Standards

Every implementation must follow:

```text
docs/engineering/04-coding-standards.md
```

No exceptions.

---

# Documentation Policy

Every architecture change must update:

* Engineering documents
* README
* ROADMAP
* Implementation Specification when required

Documentation is part of the feature.

---

# Testing Policy

Every feature requires:

* Unit tests

* Integration tests

End-to-end tests are required for complete workflows.

A feature is incomplete if testing is missing.

---

# Logging Policy

Every long-running operation must log:

* Start
* Completion
* Duration
* Errors
* Retry attempts

Sensitive information must never be written to logs.

---

# Error Handling

Every public operation must:

* Validate input
* Return structured errors
* Log failures
* Support recovery when possible

Do not suppress exceptions.

---

# Security Rules

Never:

* Commit secrets
* Hardcode API keys
* Disable validation
* Bypass security checks

All configuration must come from approved configuration sources.

---

# Performance Rules

Target hardware:

* Intel i9-13900H
* RTX 4070 Laptop (8 GB VRAM)
* 32 GB RAM

Optimize for this configuration.

Avoid loading multiple large AI models simultaneously.

Prefer streaming over loading entire media files into memory.

---

# Git Workflow

Use feature branches.

Commit frequently.

Keep commits focused.

Update ROADMAP.md after completing each milestone.

---

# Code Review Checklist

Before completing any implementation:

* Builds successfully
* Lint passes
* Tests pass
* Documentation updated
* ROADMAP updated
* Logging implemented
* Error handling implemented
* Architecture preserved

---

# AI Coding Agent Rules

Before making any changes:

1. Read IMPLEMENTATION_SPEC.md.

2. Read ENGINEERING.md.

3. Read the relevant engineering documents.

4. Implement only the requested phase.

5. Do not implement future phases.

6. Do not modify unrelated files.

7. Explain architectural changes before applying them.

8. Update documentation if architecture changes.

9. Update ROADMAP.md after completing the task.

10. Stop after the requested work is complete and wait for review.

---

# Definition of Done

A task is complete only when:

* Code builds successfully.
* Tests pass.
* Documentation is updated.
* ROADMAP is updated.
* No TODO placeholders remain.
* No hardcoded configuration values remain.
* Logging is implemented.
* Error handling is implemented.
* The implementation follows the Engineering Handbook.
* The implementation follows the Implementation Specification.

---

# Final Rule

If uncertainty exists:

Stop.

Consult the Engineering Handbook.

Do not invent architecture, interfaces, or behavior that is not documented.
