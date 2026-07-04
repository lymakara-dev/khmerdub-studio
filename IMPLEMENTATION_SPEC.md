# IMPLEMENTATION_SPEC.md

# KhmerDub Studio Implementation Specification

Version: 1.0

Status: Master Implementation Guide

---

# Purpose

This document defines the exact implementation order for KhmerDub Studio.

Unlike the Engineering Handbook, which explains architecture and standards, this document tells the AI coding agent exactly **what to build, in what order, and what "done" means**.

Every implementation session must begin by reading:

1. IMPLEMENTATION_SPEC.md
2. ENGINEERING.md
3. The relevant engineering document(s)

---

# Primary Objective

Build a professional desktop application capable of translating videos into natural Khmer speech.

The application must:

* Process hundreds of queued videos
* Support cloud AI providers
* Support local AI models
* Resume interrupted jobs
* Produce production-quality output

---

# Target Platform

Operating System

Ubuntu 25+

Hardware

CPU

Intel i9-13900H

GPU

RTX 4070 Laptop

VRAM

8 GB

RAM

32 GB

Storage

1 TB NVMe SSD

Optimize every feature for this hardware.

---

# Technology Stack

Desktop

* Electron

Frontend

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

---

# Development Rules

Never skip phases.

Never mix multiple milestones.

Never implement unfinished future features.

Never modify architecture without updating documentation.

Always update ROADMAP.md.

Always update tests.

Always update documentation.

---

# Build Order

## Phase 0

Documentation

Tasks

* Validate documentation
* Review Engineering Handbook
* Verify folder structure
* Verify dependencies

Deliverables

* Clean documentation
* Approved architecture

---

## Phase 1

Project Foundation

Build

* Electron
* React
* FastAPI
* SQLite
* Logging
* Configuration
* IPC
* Dependency Injection

Definition of Done

* Application launches
* Backend starts automatically
* Frontend connects successfully
* Logging works
* Configuration loads

---

## Phase 2

Project Management

Build

* Create Project
* Open Project
* Save Project
* Delete Project
* Recent Projects

Definition of Done

Projects persist correctly.

---

## Phase 3

Video Import

Build

* Import videos
* Folder import
* Drag and drop
* Metadata extraction
* Duplicate detection

Definition of Done

Imported videos appear in the project library.

---

## Phase 4

Queue Engine

Build

* Queue
* Scheduler
* Pause
* Resume
* Retry
* Cancel
* Priority
* Persistence

Definition of Done

Queue survives restart.

---

## Phase 5

Media Pipeline

Build

* FFprobe
* Audio extraction
* Waveform generation
* Thumbnail generation

Definition of Done

Audio extracted successfully.

---

## Phase 6

Speech Recognition

Build

Providers

Local

* Faster-Whisper

Cloud

* Whisper API
* Google Speech

Definition of Done

Timestamped transcript generated.

---

## Phase 7

Speaker Analysis

Build

* Diarization
* Gender estimation
* Language detection

Definition of Done

Speaker timeline generated.

---

## Phase 8

Translation

Build

Providers

Local

* Ollama

Cloud

* Gemini
* OpenAI

Definition of Done

Natural Khmer translation produced.

---

## Phase 9

Khmer Refinement

Build

* Grammar correction
* Terminology normalization
* Style refinement

Definition of Done

Readable Khmer output.

---

## Phase 10

Speech Synthesis

Build

Providers

* XTTS
* ElevenLabs
* Google TTS

Definition of Done

Natural Khmer speech generated.

---

## Phase 11

Timeline

Build

* Timeline
* Waveforms
* Speaker regions
* Subtitle regions

Definition of Done

Timeline editable.

---

## Phase 12

Audio Alignment

Build

* Speed matching
* Pause insertion
* Synchronization

Definition of Done

Audio synchronized.

---

## Phase 13

Rendering

Build

* Audio mixing
* Subtitle rendering
* NVENC encoding

Definition of Done

Playable MP4 exported.

---

## Phase 14

Export

Build

Formats

* MP4
* MOV
* MKV
* WAV
* MP3
* SRT
* VTT

Definition of Done

All exports validated.

---

## Phase 15

Settings

Build

* Providers
* Queue
* Rendering
* Theme
* Keyboard shortcuts

Definition of Done

Settings persist.

---

## Phase 16

Performance

Optimize

* GPU memory
* CPU usage
* Disk IO
* Cache
* Rendering

Definition of Done

Stable on target hardware.

---

## Phase 17

Testing

Implement

* Unit tests
* Integration tests
* End-to-end tests
* Benchmark tests

Definition of Done

All tests pass.

---

## Phase 18

Release Candidate

Requirements

* Documentation complete
* Bugs fixed
* Benchmarks recorded
* Packaging works

Definition of Done

Ready for public beta.

---

# Folder Ownership

Frontend owns:

* UI
* State
* Components
* Routing

Backend owns:

* Queue
* Database
* AI
* Providers
* Rendering

Shared owns:

* Contracts
* Types
* Events

---

# Coding Standards

Every implementation must follow:

* docs/engineering/04-coding-standards.md

---

# API Rules

Every endpoint must follow:

* docs/engineering/20-api-ipc-specification.md

---

# Provider Rules

Every provider must follow:

* docs/engineering/18-provider-sdk-specification.md

---

# Queue Rules

Every queue change must follow:

* docs/engineering/10-queue-system.md

---

# AI Rules

Every AI feature must follow:

* docs/engineering/07-ai-pipeline.md

---

# FFmpeg Rules

Every media operation must follow:

* docs/engineering/22-ffmpeg-cookbook.md

---

# Completion Requirements

A task is complete only when:

* Builds successfully
* Passes linting
* Passes tests
* Documentation updated
* ROADMAP updated
* No architecture violations
* No TODO placeholders
* No hardcoded values
* Logging implemented
* Error handling implemented

---

# Mandatory Codex Instructions

Before making any code changes:

1. Read IMPLEMENTATION_SPEC.md.
2. Read ENGINEERING.md.
3. Read the relevant engineering documents.
4. Build only the current phase.
5. Do not implement future phases.
6. Do not change architecture without updating documentation.
7. Keep commits small and focused.
8. Update ROADMAP.md after each completed phase.
9. Add or update tests for every new feature.
10. Stop after completing the requested phase and wait for review.

This document is the authoritative implementation guide for KhmerDub Studio.
