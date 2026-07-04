# 19 Database ERD & Schema Specification

> KhmerDub Studio Engineering Handbook Part 19 (Extended)

## Purpose

This document expands the logical database design into an
implementation-ready schema specification. It defines entities,
relationships, indexes, constraints, migrations, and database
conventions.

------------------------------------------------------------------------

# Database Engine

-   SQLite 3
-   SQLAlchemy ORM
-   Alembic migrations
-   WAL mode
-   Foreign keys enabled

------------------------------------------------------------------------

# Entity Relationship Diagram

``` text
Project
  │
  ├── Videos
  │      │
  │      ├── Jobs
  │      │     ├── Stage Checkpoints
  │      │     └── Render Jobs
  │      │
  │      ├── Transcript
  │      │      ├── Segments
  │      │      ├── Speakers
  │      │      └── Translation
  │      │
  │      └── Assets
  │
  └── Settings
```

------------------------------------------------------------------------

# Naming Rules

Tables:

-   plural
-   snake_case

Columns:

-   snake_case

Primary keys:

-   UUID

Foreign keys:

-   `<table>_id`

Timestamps:

-   created_at
-   updated_at

------------------------------------------------------------------------

# Core Tables

## projects

Primary key:

-   id

Required fields:

-   name
-   root_path

Optional:

-   description
-   thumbnail_path

Indexes:

-   name

------------------------------------------------------------------------

## videos

Relationships:

-   belongs to project

Metadata:

-   width
-   height
-   fps
-   duration_ms
-   video_codec
-   audio_codec
-   checksum

Unique constraint:

-   project_id + checksum

------------------------------------------------------------------------

## jobs

One active pipeline per video.

Fields:

-   status
-   stage
-   progress
-   priority
-   retry_count
-   error_code
-   error_message

Indexes:

-   status
-   priority
-   stage

------------------------------------------------------------------------

## stage_checkpoints

Stores resumable progress.

Fields:

-   job_id
-   stage
-   completed
-   duration_ms
-   metadata_json

Composite index:

-   job_id
-   stage

------------------------------------------------------------------------

## transcripts

Stores provider output.

Fields:

-   provider
-   language
-   confidence
-   raw_json

------------------------------------------------------------------------

## transcript_segments

Fields:

-   transcript_id
-   speaker_id
-   sequence
-   start_ms
-   end_ms
-   text
-   confidence

Index:

-   transcript_id
-   sequence

------------------------------------------------------------------------

## speakers

Fields:

-   label
-   estimated_gender
-   confidence

Unique:

-   transcript_id + label

------------------------------------------------------------------------

## translations

Fields:

-   source_text
-   translated_text
-   provider
-   reviewed
-   glossary_version

Index:

-   provider

------------------------------------------------------------------------

## voice_assignments

Fields:

-   speaker_id
-   provider
-   voice_name
-   pitch
-   speed

------------------------------------------------------------------------

## tts_outputs

Fields:

-   translation_id
-   audio_path
-   duration_ms
-   checksum

------------------------------------------------------------------------

## render_jobs

Fields:

-   encoder
-   preset
-   output_path
-   completed
-   render_duration_ms

------------------------------------------------------------------------

## assets

Tracks generated files.

Types:

-   waveform
-   thumbnail
-   subtitle
-   audio
-   preview

------------------------------------------------------------------------

## settings

Scope:

-   global
-   project

Store:

-   key
-   value
-   value_type

------------------------------------------------------------------------

## cache_entries

Cache types:

-   transcript
-   translation
-   tts
-   metadata

Expiration optional.

------------------------------------------------------------------------

## logs

Fields:

-   severity
-   category
-   source
-   message
-   context_json

Retention configurable.

------------------------------------------------------------------------

# Constraints

-   Foreign keys enforced.
-   Cascade updates enabled.
-   Restrict deletes on active jobs.
-   Unique checksums per project.

------------------------------------------------------------------------

# Index Strategy

Index frequently queried columns:

-   project_id
-   job status
-   stage
-   provider
-   created_at
-   checksum

Avoid indexing large text columns.

------------------------------------------------------------------------

# Transactions

Wrap:

-   Queue updates
-   Stage completion
-   Render completion
-   Bulk imports

Rollback on failure.

------------------------------------------------------------------------

# Migration Policy

Rules:

-   One feature per migration.
-   Never edit historical migrations.
-   Every migration reversible.
-   Test upgrade and downgrade.

------------------------------------------------------------------------

# Backup

Support:

-   SQLite backup API
-   Project export
-   Automatic pre-migration backup

------------------------------------------------------------------------

# Integrity Checks

Run periodically:

-   Foreign key check
-   Checksum validation
-   Orphan detection
-   Cache cleanup

------------------------------------------------------------------------

# Performance Guidelines

-   Prepared statements
-   Batch inserts
-   Lazy relationship loading
-   Avoid N+1 queries
-   Archive old logs

------------------------------------------------------------------------

# Review Checklist

-   Schema normalized
-   Constraints verified
-   Indexes justified
-   Migrations tested
-   ERD updated
-   Documentation synchronized

This specification serves as the implementation reference for all
database development in KhmerDub Studio.
