# KhmerDub Studio Documentation

Welcome to the official documentation for KhmerDub Studio.

This directory contains all engineering, architecture, specifications, research, and design documents used throughout the project.

---

# Documentation Structure

```text
docs/
├── engineering/
├── specifications/
├── architecture/
├── adr/
├── api/
├── pipeline/
├── design/
├── diagrams/
├── benchmarks/
└── research/
```

---

# Reading Order

New contributors and AI coding agents should read the documentation in the following order.

1. `/IMPLEMENTATION_SPEC.md`
2. `/ENGINEERING.md`
3. `/ARCHITECTURE_DECISIONS.md`
4. `/ROADMAP.md`
5. `docs/engineering/`

After completing the engineering handbook, continue with the relevant specification documents for the feature being implemented.

---

# Engineering Handbook

Location:

```text
docs/engineering/
```

Documents:

| No. | Document                            |
| --- | ----------------------------------- |
| 01  | Project Vision                      |
| 02  | System Architecture                 |
| 03  | Project Structure                   |
| 04  | Coding Standards                    |
| 05  | Backend Architecture                |
| 06  | Frontend Architecture               |
| 07  | AI Pipeline                         |
| 08  | Provider System                     |
| 09  | Video Processing                    |
| 10  | Queue System                        |
| 11  | Database Design                     |
| 12  | Electron IPC                        |
| 13  | UI/UX Guidelines                    |
| 14  | Testing Strategy                    |
| 15  | Security & Performance              |
| 16  | Deployment & Roadmap                |
| 17  | AI Prompt Library                   |
| 18  | Provider SDK Specification          |
| 19  | Database ERD & Schema Specification |
| 20  | API & IPC Specification             |
| 21  | UI Component Specification          |
| 22  | FFmpeg Cookbook                     |
| 23  | AI Model Benchmark Guide            |

---

# Specifications

Location:

```text
docs/specifications/
```

Purpose:

Implementation-level specifications for each subsystem.

Examples:

* API Specification
* Database Schema
* Queue Scheduler
* Provider Configuration
* Rendering Pipeline
* UI Components
* Plugin SDK

---

# Architecture

Location:

```text
docs/architecture/
```

Contents:

* System overview
* Component diagrams
* Deployment diagrams
* Data flow diagrams
* Sequence diagrams

---

# Architecture Decision Records

Location:

```text
docs/adr/
```

Contains one Architecture Decision Record (ADR) per file.

Each ADR explains:

* Context
* Decision
* Alternatives
* Consequences
* Migration strategy

---

# API Documentation

Location:

```text
docs/api/
```

Contains:

* Provider documentation
* API references
* Request and response examples
* Integration notes

---

# AI Pipeline

Location:

```text
docs/pipeline/
```

Contains:

* Processing flow
* Translation pipeline
* Queue stages
* AI workflow diagrams

---

# UI & Design

Location:

```text
docs/design/
```

Contains:

* UI guidelines
* Wireframes
* Mockups
* Component references
* User experience documentation

---

# Diagrams

Location:

```text
docs/diagrams/
```

Contains:

* Architecture diagrams
* Database ER diagrams
* Sequence diagrams
* Queue flow diagrams
* AI pipeline diagrams

---

# Benchmarks

Location:

```text
docs/benchmarks/
```

Contains:

* Model benchmarks
* Rendering benchmarks
* Hardware performance reports
* Latency measurements
* Throughput measurements

---

# Research

Location:

```text
docs/research/
```

Contains:

* Ideas
* Experiments
* Feasibility studies
* Technology evaluations
* Future improvements

---

# Documentation Standards

All documentation should:

* Use Markdown.
* Follow consistent formatting.
* Include clear headings.
* Be version controlled.
* Be updated alongside implementation changes.
* Reference related documents when applicable.

---

# Documentation Ownership

| Document                  | Purpose                          |
| ------------------------- | -------------------------------- |
| README.md                 | Project overview                 |
| ENGINEERING.md            | Engineering rules and standards  |
| IMPLEMENTATION_SPEC.md    | Implementation guide             |
| ARCHITECTURE_DECISIONS.md | Architecture history             |
| ROADMAP.md                | Project execution plan           |
| docs/                     | Detailed technical documentation |

---

# Keeping Documentation Current

Whenever architecture or implementation changes:

* Update the relevant engineering document.
* Update the appropriate specification.
* Record architectural changes in an ADR.
* Update the roadmap if milestones change.
* Ensure documentation matches the current implementation.

Documentation is considered part of the deliverable and must remain synchronized with the codebase.
