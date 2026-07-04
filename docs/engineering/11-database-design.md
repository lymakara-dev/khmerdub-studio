# 11 Database Design

> KhmerDub Studio Engineering Handbook Part 11 of 16

## Purpose

This document defines the logical and physical database design for
KhmerDub Studio. SQLite is the primary embedded database for application
metadata, configuration, queue state, and cached AI results. Large media
assets remain on the file system.

------------------------------------------------------------------------

# Design Principles

-   Normalize operational data.
-   Keep media outside the database.
-   Persist every recoverable state.
-   Version schema with Alembic migrations.
-   Never delete user data automatically.

------------------------------------------------------------------------

# Technology

-   SQLite
-   SQLAlchemy
-   Alembic
-   WAL mode enabled
-   Foreign keys enabled

------------------------------------------------------------------------

# Entity Overview

``` text
Project
 ├── Video
 │    ├── Job
 │    ├── Transcript
 │    ├── Translation
 │    ├── Speaker
 │    ├── VoiceAssignment
 │    └── Render
 └── Settings
```

------------------------------------------------------------------------

# Tables

## projects

Stores project metadata.

Fields:

-   id
-   name
-   description
-   root_path
-   created_at
-   updated_at

------------------------------------------------------------------------

## videos

Stores imported media.

Fields:

-   id
-   project_id
-   filename
-   source_path
-   duration_ms
-   width
-   height
-   fps
-   codec
-   audio_codec
-   status

------------------------------------------------------------------------

## jobs

Tracks processing.

Fields:

-   id
-   video_id
-   stage
-   status
-   progress
-   priority
-   retry_count
-   started_at
-   completed_at

------------------------------------------------------------------------

## transcripts

Stores speech recognition output.

Fields:

-   id
-   job_id
-   language
-   provider
-   confidence
-   content_json

------------------------------------------------------------------------

## transcript_segments

Stores timestamped speech.

Fields:

-   id
-   transcript_id
-   speaker_id
-   start_ms
-   end_ms
-   text
-   confidence

------------------------------------------------------------------------

## speakers

Fields:

-   id
-   transcript_id
-   label
-   estimated_gender
-   language
-   confidence

------------------------------------------------------------------------

## translations

Stores Khmer translation.

Fields:

-   id
-   transcript_segment_id
-   provider
-   source_text
-   translated_text
-   reviewed
-   reviewer

------------------------------------------------------------------------

## voice_assignments

Maps speakers to voices.

Fields:

-   id
-   speaker_id
-   provider
-   voice_name
-   gender
-   custom

------------------------------------------------------------------------

## tts_outputs

Stores generated speech metadata.

Fields:

-   id
-   translation_id
-   audio_path
-   duration_ms
-   provider
-   checksum

------------------------------------------------------------------------

## renders

Tracks exports.

Fields:

-   id
-   job_id
-   output_path
-   encoder
-   resolution
-   bitrate
-   render_time_ms

------------------------------------------------------------------------

## settings

Stores application configuration.

Categories:

-   General
-   Providers
-   Rendering
-   Queue
-   Appearance

------------------------------------------------------------------------

## cache_entries

Stores reusable AI output.

Fields:

-   cache_key
-   cache_type
-   provider
-   checksum
-   created_at
-   expires_at

------------------------------------------------------------------------

## logs

Stores structured events.

Fields:

-   timestamp
-   severity
-   source
-   job_id
-   message

------------------------------------------------------------------------

# Relationships

``` text
Project
 1 ───── * Videos

Video
 1 ───── * Jobs

Job
 1 ───── 1 Transcript

Transcript
 1 ───── * TranscriptSegment

Transcript
 1 ───── * Speaker

TranscriptSegment
 1 ───── 1 Translation

Translation
 1 ───── 1 TTSOutput
```

------------------------------------------------------------------------

# Indexes

Create indexes for:

-   job status
-   job stage
-   project id
-   video id
-   transcript id
-   speaker id
-   cache key

Avoid unnecessary indexes.

------------------------------------------------------------------------

# Transactions

Wrap:

-   queue updates
-   checkpoint writes
-   render completion
-   provider cache updates

Commit atomically.

------------------------------------------------------------------------

# Migrations

Rules:

-   Never edit applied migrations.
-   One logical change per migration.
-   Include rollback.
-   Test upgrade and downgrade.

------------------------------------------------------------------------

# Backups

Support:

-   Manual backup
-   Automatic scheduled backup
-   Export project metadata
-   Restore from backup

------------------------------------------------------------------------

# Data Retention

Keep:

-   Projects
-   Queue history
-   Translation history

Purge:

-   Temporary cache
-   Expired cache entries

Only with user approval.

------------------------------------------------------------------------

# Performance

-   WAL mode
-   Prepared statements
-   Batch inserts
-   Lazy loading
-   Avoid N+1 queries

------------------------------------------------------------------------

# Security

-   Validate paths
-   Sanitize filenames
-   Parameterized queries only
-   Encrypt secrets outside SQLite

------------------------------------------------------------------------

# Testing

Verify:

-   Constraints
-   Foreign keys
-   Cascade rules
-   Migration integrity
-   Backup and restore

------------------------------------------------------------------------

# Review Checklist

-   Schema normalized
-   Foreign keys valid
-   Indexes reviewed
-   Migrations added
-   Tests updated
-   Documentation updated

This schema provides a resilient foundation for KhmerDub Studio while
remaining lightweight and portable.
