# docs/specifications/database/schema.md

# Database Schema Specification

Version: 1.0

Status: Active

Owner: Backend Team

---

# Purpose

This document defines the complete database implementation for KhmerDub Studio.

Unlike the engineering handbook, this document specifies the actual tables, relationships, indexes, constraints, naming rules, migration strategy, and implementation requirements.

This is the authoritative reference for all database development.

---

# Database Engine

Database

SQLite 3

ORM

SQLAlchemy 2.x

Migration Tool

Alembic

Journal Mode

WAL

Foreign Keys

Enabled

---

# Design Goals

The database must:

* Start instantly
* Be portable
* Require zero installation
* Support recovery
* Support queue persistence
* Store metadata only
* Never store video files

---

# Storage Strategy

Database stores

* Projects
* Videos
* Queue
* Jobs
* Transcripts
* Speakers
* Translations
* Voice assignments
* Settings
* Logs
* Cache metadata

Filesystem stores

* Videos
* Audio
* Waveforms
* Thumbnails
* Subtitle files
* Rendered videos

---

# UUID Policy

Every table uses

```text
id TEXT PRIMARY KEY
```

UUID Version

UUID v7 (preferred)

Fallback

UUID v4

IDs never change.

---

# Timestamp Policy

Every table includes

```text
created_at

updated_at
```

Format

UTC ISO-8601

Example

```text
2026-07-03T15:30:12Z
```

---

# Tables

## projects

Purpose

Represents a user project.

Fields

```text
id

name

description

root_path

thumbnail_path

created_at

updated_at
```

Indexes

```text
name
```

---

## videos

Purpose

Imported videos.

Fields

```text
id

project_id

filename

absolute_path

checksum

width

height

fps

duration_ms

video_codec

audio_codec

status

created_at

updated_at
```

Unique

```text
project_id + checksum
```

---

## jobs

Purpose

Tracks processing.

Fields

```text
id

video_id

status

stage

priority

progress

retry_count

started_at

completed_at

error_code

error_message
```

Indexes

```text
status

stage

priority
```

---

## checkpoints

Purpose

Stores pipeline progress.

Fields

```text
id

job_id

stage

completed

duration_ms

metadata_json

created_at
```

---

## transcripts

Purpose

Speech recognition result.

Fields

```text
id

job_id

provider

language

confidence

raw_json

created_at
```

---

## transcript_segments

Purpose

Timestamped dialogue.

Fields

```text
id

transcript_id

speaker_id

sequence

start_ms

end_ms

text

confidence
```

Composite Index

```text
transcript_id

sequence
```

---

## speakers

Purpose

Detected speakers.

Fields

```text
id

transcript_id

label

estimated_gender

language

confidence
```

Unique

```text
transcript_id

label
```

---

## translations

Purpose

Khmer translations.

Fields

```text
id

segment_id

provider

source_text

translated_text

reviewed

reviewed_by

prompt_version

created_at
```

---

## voice_assignments

Purpose

Maps speakers to voices.

Fields

```text
id

speaker_id

provider

voice_name

speed

pitch

created_at
```

---

## tts_outputs

Purpose

Generated Khmer speech.

Fields

```text
id

translation_id

audio_path

duration_ms

checksum

provider

created_at
```

---

## render_jobs

Purpose

Tracks exports.

Fields

```text
id

job_id

encoder

preset

resolution

output_path

duration_ms

status

created_at
```

---

## assets

Purpose

Generated assets.

Types

* Waveform
* Thumbnail
* Subtitle
* Preview
* Audio

Fields

```text
id

video_id

asset_type

path

checksum

created_at
```

---

## settings

Purpose

Application configuration.

Fields

```text
id

scope

key

value

value_type

updated_at
```

Scopes

* Global
* Project

---

## cache_entries

Purpose

Reusable AI cache.

Fields

```text
id

cache_key

cache_type

provider

checksum

expires_at

created_at
```

---

## logs

Purpose

Structured logging.

Fields

```text
id

timestamp

severity

category

job_id

message

context_json
```

---

# Relationships

```text
Project

1

↓

Many Videos

↓

Many Jobs

↓

One Transcript

↓

Many Segments

↓

One Translation

↓

One TTS Output
```

---

# Cascade Rules

Delete Project

↓

Delete Videos

↓

Delete Jobs

↓

Delete Checkpoints

↓

Delete Transcript

↓

Delete Segments

↓

Delete Translation

↓

Delete TTS Metadata

Generated media files are removed separately by the cleanup service.

---

# Index Policy

Create indexes only for:

* Foreign keys
* Queue status
* Queue stage
* Provider
* Project
* Video
* Created date
* Checksum

Never index large text fields.

---

# Transactions

Wrap these operations in a transaction:

* Import project
* Import videos
* Queue creation
* Stage completion
* Translation
* Rendering completion
* Cache updates

Rollback on failure.

---

# Migration Rules

Every migration must:

* Be reversible
* Include upgrade
* Include downgrade
* Contain one logical change
* Be tested before merge

Never modify an existing migration.

Create a new migration instead.

---

# Backup Strategy

Automatic backups before:

* Schema migration
* Bulk import
* Project upgrade

Backups are stored inside the project directory.

---

# Performance Requirements

Target:

* Database opens in under 100 ms.
* Project load under 500 ms.
* Queue lookup under 10 ms.
* Job update under 5 ms.

---

# Security

Never store:

* API keys
* Passwords
* OAuth tokens

Sensitive configuration belongs in secure application storage.

---

# Testing

Verify:

* Foreign keys
* Constraints
* Unique indexes
* Migrations
* Backup restore
* Transaction rollback

---

# Definition of Done

The database implementation is complete when:

* All tables exist.
* Relationships are enforced.
* Foreign keys are enabled.
* Indexes are created.
* Alembic migrations succeed.
* Rollback succeeds.
* Tests pass.
* Documentation is synchronized.

This document is the authoritative specification for the KhmerDub Studio database implementation.
