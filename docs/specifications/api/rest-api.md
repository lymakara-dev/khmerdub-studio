# REST API Specification

...

# docs/specifications/api/rest-api.md

# REST API Specification

Version: 1.0

Part: 1 of 4

Status: Active

Owner: Backend Team

---

# Purpose

This document defines the REST API used by KhmerDub Studio.

The API is the communication contract between:

* Electron Main Process
* FastAPI Backend
* Future SDKs
* Future CLI tools

This specification is the authoritative source for all API development.

---

# Design Principles

The API must be:

* Versioned
* Predictable
* Strongly typed
* Self-documenting
* Backward compatible
* Consistent
* Secure
* Easy to test

Every endpoint follows the same conventions.

---

# Base URL

Development

```text
http://127.0.0.1:8000/api/v1
```

Production

Configured dynamically by Electron.

---

# Versioning

Current version

```text
v1
```

Base path

```text
/api/v1
```

Breaking changes require:

* New API version
* Migration guide
* Updated documentation

Never introduce breaking changes inside the same version.

---

# Content Type

All requests

```text
Content-Type: application/json
```

Exceptions

Multipart upload

```text
multipart/form-data
```

Streaming

```text
text/event-stream
```

---

# HTTP Methods

GET

Read data.

POST

Create resources.

PUT

Replace an entire resource.

PATCH

Partial update.

DELETE

Delete resource.

Never use GET to modify state.

---

# Naming Rules

Use:

```text
snake_case
```

for JSON fields.

Use:

```text
kebab-case
```

for URL segments.

Examples

Good

```text
/project-settings
```

Good

```json
{
    "project_name": "...",
    "video_count": 15
}
```

---

# Standard Response

Every successful response follows:

```json
{
  "success": true,
  "data": {},
  "meta": {}
}
```

Example

```json
{
  "success": true,
  "data": {
    "id": "proj_01",
    "name": "Tutorial"
  },
  "meta": {
    "timestamp": "2026-07-03T15:30:00Z"
  }
}
```

---

# Standard Error Response

Every failure returns

```json
{
  "success": false,
  "error": {
    "code": "PROJECT_NOT_FOUND",
    "message": "Project does not exist.",
    "recoverable": true
  }
}
```

Never return raw Python exceptions.

Never expose stack traces.

---

# Metadata

Every response may include:

```json
{
    "request_id": "...",
    "api_version": "v1",
    "processing_time_ms": 15
}
```

Useful for debugging.

---

# HTTP Status Codes

200

Success

201

Created

204

No Content

400

Bad Request

401

Unauthorized

403

Forbidden

404

Not Found

409

Conflict

422

Validation Error

429

Rate Limited

500

Internal Error

503

Provider Unavailable

Use status codes consistently.

---

# Error Code Format

Pattern

```text
CATEGORY_REASON
```

Examples

```text
PROJECT_NOT_FOUND

QUEUE_BUSY

INVALID_VIDEO

INVALID_PROVIDER

MODEL_NOT_FOUND

RENDER_FAILED

TRANSLATION_FAILED

DATABASE_ERROR
```

Error codes never change once published.

---

# Request Validation

Every endpoint validates:

* Required fields
* Data types
* Maximum length
* Enum values
* UUID format
* File existence
* Path safety

Reject invalid requests immediately.

---

# UUID Rules

Every entity ID uses:

```text
UUID v7
```

Example

```text
0197a38e-0f2e-7b2b-98d0-11c53a6d73fa
```

IDs are immutable.

---

# Date Format

All timestamps

UTC

ISO-8601

Example

```text
2026-07-03T15:41:02Z
```

Never use local time.

---

# Pagination

List endpoints support:

```json
{
  "page": 1,
  "page_size": 50
}
```

Response

```json
{
  "success": true,
  "data": [],
  "meta": {
    "page": 1,
    "page_size": 50,
    "total_items": 300,
    "total_pages": 6
  }
}
```

---

# Sorting

Syntax

```text
sort_by=name

sort_order=asc
```

Supported values

Ascending

Descending

Unknown fields return validation errors.

---

# Filtering

Example

```text
status=running

provider=ollama

priority=high
```

Filters may be combined.

---

# Search

Pattern

```text
search=tutorial
```

Search behavior

Case insensitive.

Trim whitespace.

Ignore duplicate spaces.

---

# Field Selection

Future support

Example

```text
fields=id,name,status
```

Allows lightweight responses.

---

# Idempotency

Safe operations

GET

DELETE

PUT

may be retried.

POST supports optional

```text
Idempotency-Key
```

for future cloud synchronization.

---

# Authentication

Current

Desktop only

No authentication required.

Future

OAuth

Team accounts

Cloud synchronization

API tokens

Authentication must remain optional until required.

---

# Authorization

Future role model

Admin

Editor

Viewer

Currently all desktop users have full access.

---

# Rate Limiting

Local APIs

No limit.

Cloud providers

Provider-specific limits.

Queue requests instead of failing immediately.

---

# Compression

Future

Support

```text
gzip
```

for large payloads.

---

# Caching

Cache only:

* Health endpoints
* Provider capabilities
* Settings metadata

Do not cache queue state.

---

# Security

Reject:

* Path traversal
* Invalid UUIDs
* Oversized payloads
* Invalid JSON
* Unknown enum values

Validate everything.

---

# Logging

Every request records:

* Request ID
* Endpoint
* Method
* Duration
* Status
* Error Code
* Payload Size

Sensitive values must be masked.

---

# Definition of Done

The API foundation is complete when:

* Versioning implemented.
* Standard response model implemented.
* Error model implemented.
* Validation middleware implemented.
* Logging middleware implemented.
* Security checks implemented.
* OpenAPI generated successfully.

This document defines the foundation of the KhmerDub Studio REST API.


...

# docs/specifications/api/rest-api.md

# REST API Specification

Version: 1.0

Part: 2 of 4

Status: Active

Owner: Backend Team

---

# Resource Overview

Version 1 exposes the following resources:

```text
Projects
Videos
Queue
Jobs
Assets
```

Every resource follows the API conventions defined in Part 1.

---

# Project Resource

Represents a KhmerDub Studio project.

## Project Model

```json
{
    "id": "uuid",
    "name": "My Project",
    "description": "Optional description",
    "root_path": "/home/user/projects/project1",
    "thumbnail_path": "...",
    "video_count": 8,
    "created_at": "...",
    "updated_at": "..."
}
```

---

# Create Project

```http
POST /projects
```

Request

```json
{
    "name": "Documentary",
    "description": "National Geographic Series",
    "root_path": "/home/makara/Videos/Documentary"
}
```

Validation

* name required
* name ≤ 255 characters
* root_path exists
* project name unique

Response

```http
201 Created
```

Returns complete Project object.

---

# List Projects

```http
GET /projects
```

Supports

* pagination
* search
* sorting

Query

```text
?page=1&page_size=25
```

Returns

```json
{
    "success": true,
    "data": [
        { ...project... }
    ],
    "meta": {
        "page": 1,
        "total_items": 20
    }
}
```

---

# Get Project

```http
GET /projects/{project_id}
```

Returns

* project
* statistics
* latest queue state

404 if project does not exist.

---

# Update Project

```http
PATCH /projects/{project_id}
```

Fields

* name
* description

Root path cannot be modified.

---

# Delete Project

```http
DELETE /projects/{project_id}
```

Behavior

Removes

* database records
* cache
* temporary files

Never delete original imported videos.

Returns

```http
204 No Content
```

---

# Video Resource

Represents imported media.

---

# Video Model

```json
{
    "id": "...",
    "project_id": "...",
    "filename": "lesson01.mp4",
    "checksum": "...",
    "duration_ms": 123456,
    "width": 1920,
    "height": 1080,
    "fps": 30,
    "status": "READY"
}
```

---

# Import Videos

```http
POST /videos/import
```

Content-Type

```text
multipart/form-data
```

Fields

```text
project_id

files[]
```

Validation

* supported format
* duplicate detection
* checksum
* file readable

Response

```json
{
    "imported": 12,
    "duplicates": 2,
    "failed": 1
}
```

---

# List Videos

```http
GET /videos
```

Supports

* project filter
* status filter
* search
* pagination

---

# Get Video

```http
GET /videos/{video_id}
```

Returns

* metadata
* queue status
* transcript status
* translation status
* render status

---

# Delete Video

```http
DELETE /videos/{video_id}
```

Removes

* metadata
* queue
* transcript
* translation
* cache

Original file remains untouched.

---

# Queue Resource

Controls background processing.

---

# Queue Model

```json
{
    "status": "RUNNING",
    "active_job": "...",
    "waiting": 12,
    "completed": 80,
    "failed": 2
}
```

---

# Start Queue

```http
POST /queue/start
```

Starts processing waiting jobs.

Returns

Queue state.

---

# Pause Queue

```http
POST /queue/pause
```

Behavior

* finish current atomic task
* save checkpoint
* release resources

---

# Resume Queue

```http
POST /queue/resume
```

Behavior

Resume from latest checkpoint.

---

# Cancel Queue

```http
POST /queue/cancel
```

Behavior

Cancel remaining jobs.

Current stage completes safely.

---

# Retry Failed Jobs

```http
POST /queue/retry
```

Body

```json
{
    "failed_only": true
}
```

---

# Queue Status

```http
GET /queue/status
```

Returns

```json
{
    "running": true,
    "active_job": "...",
    "progress": 42,
    "eta_ms": 320000
}
```

---

# Job Resource

Represents one processing pipeline.

---

# Job Model

```json
{
    "id": "...",
    "video_id": "...",
    "stage": "TRANSLATION",
    "status": "RUNNING",
    "progress": 63,
    "retry_count": 1,
    "provider": "ollama"
}
```

---

# List Jobs

```http
GET /jobs
```

Supports

* status
* provider
* project
* stage
* pagination

---

# Get Job

```http
GET /jobs/{job_id}
```

Returns

Complete job information.

---

# Job Stages

```http
GET /jobs/{job_id}/stages
```

Returns

```json
[
    {
        "stage": "TRANSCRIBE",
        "completed": true,
        "duration_ms": 18000
    }
]
```

---

# Job Logs

```http
GET /jobs/{job_id}/logs
```

Supports

```text
limit

severity
```

Returns structured logs only.

---

# Retry Job

```http
POST /jobs/{job_id}/retry
```

Behavior

Resume from last valid checkpoint.

---

# Cancel Job

```http
POST /jobs/{job_id}/cancel
```

Behavior

Safely stop processing.

Persist current state.

---

# Asset Resource

Represents generated files.

Examples

* waveform
* subtitles
* thumbnails
* preview
* rendered output

---

# Asset Model

```json
{
    "id": "...",
    "video_id": "...",
    "type": "waveform",
    "path": "...",
    "size": 532112,
    "checksum": "..."
}
```

---

# List Assets

```http
GET /assets
```

Supports

* project
* video
* asset type

---

# Download Asset

```http
GET /assets/{asset_id}
```

Returns

Binary file.

Supports

* waveform
* subtitles
* preview
* rendered video

---

# Delete Asset

```http
DELETE /assets/{asset_id}
```

Deletes generated asset only.

Never delete source media.

---

# Validation Rules

Every endpoint validates

* UUID format
* Ownership
* Existing project
* Existing video
* Existing job
* Existing asset

Invalid resources return

```http
404 Not Found
```

---

# Error Codes

Possible errors

```text
PROJECT_NOT_FOUND

VIDEO_NOT_FOUND

JOB_NOT_FOUND

QUEUE_ALREADY_RUNNING

QUEUE_NOT_RUNNING

INVALID_MEDIA

UNSUPPORTED_FORMAT

DUPLICATE_VIDEO

CHECKSUM_FAILED

IMPORT_FAILED

CHECKPOINT_NOT_FOUND
```

---

# Definition of Done

Resource implementation is complete when

* CRUD operations implemented
* Validation implemented
* Errors standardized
* Pagination implemented
* Filtering implemented
* Logging implemented
* OpenAPI documentation generated
* Integration tests passing

This document defines the implementation contract for Projects, Videos, Queue, Jobs, and Assets.

...

# docs/specifications/api/rest-api.md

# REST API Specification

Version: 1.0

Part: 3 of 4

Status: Active

Owner: Backend Team

---

# Overview

This section defines the APIs responsible for the AI pipeline.

These APIs expose:

* Transcript management
* Translation
* Speaker detection
* Voice assignment
* TTS generation
* Provider management
* Settings
* Health monitoring
* Streaming events

These endpoints are the core of KhmerDub Studio.

---

# Transcript Resource

Represents speech recognition output.

---

## Transcript Model

```json id="1e5ylv"
{
    "id": "...",
    "job_id": "...",
    "provider": "faster-whisper",
    "language": "en",
    "confidence": 0.98,
    "segments": 132
}
```

---

## Get Transcript

```http id="j19n18"
GET /transcripts/{transcript_id}
```

Returns

* metadata
* language
* provider
* confidence
* statistics

---

## Get Transcript Segments

```http id="08r7f5"
GET /transcripts/{transcript_id}/segments
```

Returns

```json id="e7gzzv"
[
    {
        "sequence": 1,
        "speaker": "Speaker 1",
        "start_ms": 0,
        "end_ms": 3150,
        "text": "Hello everyone."
    }
]
```

Supports

* pagination
* search
* speaker filter

---

## Update Transcript Segment

```http id="w80djl"
PATCH /transcript-segments/{segment_id}
```

Editable

* text
* speaker

Not editable

* timestamps

Updates are versioned.

---

# Translation Resource

Represents Khmer translation.

---

## Translation Model

```json id="hjlwmn"
{
    "id": "...",
    "segment_id": "...",
    "provider": "gemini",
    "source_text": "...",
    "translated_text": "...",
    "reviewed": false
}
```

---

## Translate Transcript

```http id="njv3ax"
POST /translations
```

Request

```json id="4vg46u"
{
    "transcript_id": "...",
    "provider": "ollama"
}
```

Returns

Translation job.

---

## Get Translation

```http id="zqhqsb"
GET /translations/{translation_id}
```

Returns

Complete translation.

---

## List Translation Segments

```http id="mckj39"
GET /translations/{translation_id}/segments
```

Returns

All translated dialogue.

Supports

* pagination
* search
* reviewed filter

---

## Update Translation Segment

```http id="k7jlwm"
PATCH /translation-segments/{segment_id}
```

Editable

* translated_text

Every modification records:

* timestamp
* previous value
* editor

---

## Review Translation

```http id="i5vmcu"
POST /translation-segments/{segment_id}/review
```

Marks translation as approved.

---

# Speaker Resource

---

## List Speakers

```http id="l2w6jp"
GET /speakers
```

Returns

```json id="7ydbw6"
[
    {
        "id": "...",
        "label": "Speaker 1",
        "estimated_gender": "male",
        "language": "en"
    }
]
```

---

## Update Speaker

```http id="m9npso"
PATCH /speakers/{speaker_id}
```

Editable

* name
* gender
* language

---

# Voice Assignment

---

## Assign Voice

```http id="1hjlwm"
POST /voices/assign
```

Request

```json id="pjlwm3"
{
    "speaker_id": "...",
    "provider": "xtts",
    "voice_name": "Khmer Male 01"
}
```

---

## List Voices

```http id="sjfw0b"
GET /voices
```

Supports

```text id="bqaxrm"
provider

gender

language
```

Returns

Available voices.

---

# Text-to-Speech

---

## Generate Speech

```http id="8gzlfb"
POST /tts
```

Request

```json id="t1lxo4"
{
    "translation_id": "...",
    "provider": "xtts"
}
```

Returns

Speech generation job.

---

## Get TTS Output

```http id="kl0zz8"
GET /tts/{tts_id}
```

Returns

* audio path
* duration
* provider
* checksum

---

# Provider Resource

---

## List Providers

```http id="qjlwm5"
GET /providers
```

Returns

All registered providers.

---

## Provider Model

```json id="pxkm0w"
{
    "id": "ollama",
    "category": "translation",
    "status": "healthy",
    "version": "1.2"
}
```

---

## Provider Health

```http id="e7mfph"
GET /providers/health
```

Returns

* latency
* available models
* warnings

---

## Test Provider

```http id="r1s6yf"
POST /providers/test
```

Tests connectivity.

Returns

Diagnostic report.

---

# Settings Resource

---

## Get Settings

```http id="k1m2fw"
GET /settings
```

Supports

```text id="x2prtw"
scope

category
```

---

## Update Settings

```http id="fb5a54"
PATCH /settings
```

Editable

* providers
* queue
* rendering
* appearance
* shortcuts

Validation occurs before saving.

---

# Health Resource

---

## Health Check

```http id="7w3vdo"
GET /health
```

Returns

```json id="4vjlwm"
{
    "backend": "healthy",
    "database": "healthy",
    "queue": "healthy",
    "providers": "healthy"
}
```

---

## System Information

```http id="54eptz"
GET /system
```

Returns

* CPU
* RAM
* GPU
* VRAM
* Disk
* OS
* Application version

Useful for diagnostics.

---

# Streaming

KhmerDub Studio uses

Server-Sent Events (SSE)

Electron subscribes once.

---

## Progress Stream

```http id="4jjlwm"
GET /events/progress
```

Content-Type

```text id="u80m0b"
text/event-stream
```

---

## Progress Event

```json id="7i0k1x"
{
    "event": "progress.updated",
    "job_id": "...",
    "stage": "TRANSLATION",
    "progress": 62,
    "eta_ms": 190000
}
```

---

## Queue Event

```json id="7rphm8"
{
    "event": "queue.updated",
    "waiting": 12,
    "running": 1,
    "completed": 80
}
```

---

## Provider Event

```json id="jlwmv7"
{
    "event": "provider.health",
    "provider": "ollama",
    "status": "healthy"
}
```

---

## Render Event

```json id="3ct0d0"
{
    "event": "render.completed",
    "job_id": "...",
    "output": "lesson01.mp4"
}
```

---

# Streaming Rules

Events are

* ordered
* read-only
* stateless

Clients reconnect automatically.

Missed events are recovered through normal REST endpoints.

---

# Validation Rules

Every endpoint validates

* provider exists
* transcript exists
* translation exists
* speaker exists
* settings category
* supported language
* supported voice

---

# Error Codes

```text id="pvjlwm"
TRANSCRIPT_NOT_FOUND

TRANSLATION_NOT_FOUND

SEGMENT_NOT_FOUND

VOICE_NOT_FOUND

PROVIDER_OFFLINE

INVALID_LANGUAGE

TTS_FAILED

SPEAKER_NOT_FOUND

HEALTH_CHECK_FAILED

SETTINGS_INVALID
```

---

# Definition of Done

Implementation is complete when

* Transcript API complete
* Translation API complete
* Speaker API complete
* Voice API complete
* TTS API complete
* Provider API complete
* Settings API complete
* Health API complete
* Streaming API complete
* OpenAPI updated
* Integration tests passing

This specification defines the AI-facing REST APIs and real-time communication contracts for KhmerDub Studio.

...

# docs/specifications/api/rest-api.md

# REST API Specification

Version: 1.0

Part: 4 of 4

Status: Active

Owner: Backend Team

---

# Purpose

This document defines the implementation standards that apply to every REST endpoint in KhmerDub Studio.

It covers:

* Validation
* OpenAPI
* Error registry
* Security
* Logging
* Performance
* Testing
* Versioning
* API lifecycle

---

# OpenAPI Requirements

Every endpoint must appear in Swagger.

Each endpoint includes:

* Summary
* Description
* Tags
* Request schema
* Response schema
* Error responses
* Example requests
* Example responses

Swagger documentation must never become outdated.

---

# API Tags

Standard tags:

```text id="gqzjzq"
Projects

Videos

Queue

Jobs

Transcripts

Translations

Speakers

Voices

TTS

Providers

Settings

Assets

Health

System
```

Use only one primary tag per endpoint.

---

# Request Validation

Validate before entering business logic.

Required validation:

* JSON syntax
* UUID format
* Enum values
* Required fields
* Maximum lengths
* Numeric ranges
* File existence
* Path safety

Validation failures return

```http id="y4sn8j"
422 Unprocessable Entity
```

---

# File Upload Validation

Supported video formats

```text id="lpn07w"
mp4

mov

mkv

avi

webm
```

Supported audio formats

```text id="6ptpb7"
wav

mp3

aac

ogg

flac
```

Reject unsupported formats immediately.

---

# Path Validation

Reject

* Relative traversal
* Symlink attacks
* Invalid UTF-8
* Hidden system paths
* Reserved operating system paths

Only allow approved project directories.

---

# Maximum Limits

Default limits

Video upload

```text id="4mf0g5"
No software limit
```

Only available disk space limits uploads.

Maximum filename

```text id="71zjya"
255 characters
```

Maximum JSON payload

```text id="tt0wxe"
10 MB
```

Maximum request timeout

```text id="ev55ea"
30 seconds
```

Long-running work must execute as background jobs.

---

# Background Jobs

Never block an HTTP request for:

* Speech recognition
* Translation
* TTS
* Rendering
* Thumbnail generation
* Waveform generation

Return

```http id="78kqpj"
202 Accepted
```

when background processing starts.

---

# API Lifecycle

Every request follows:

```text id="c4a2zq"
Request

↓

Validation

↓

Authentication

↓

Authorization

↓

Business Logic

↓

Persistence

↓

Logging

↓

Response
```

Every stage is observable.

---

# Middleware Stack

Order

```text id="7c8yq4"
Request ID

↓

Logging

↓

Exception Handling

↓

Validation

↓

Authentication

↓

Routing

↓

Response Compression
```

Every request receives a unique request identifier.

---

# Logging

Every request logs

* Request ID
* Method
* Endpoint
* Duration
* Status Code
* User Agent
* Payload Size
* Error Code

Sensitive values must be masked.

---

# Error Registry

Errors are grouped by category.

Project

```text id="cybpgu"
PROJECT_NOT_FOUND

PROJECT_ALREADY_EXISTS
```

Video

```text id="wq9wsj"
VIDEO_NOT_FOUND

INVALID_VIDEO

DUPLICATE_VIDEO
```

Queue

```text id="2s9gjq"
QUEUE_BUSY

QUEUE_EMPTY

QUEUE_PAUSED
```

Jobs

```text id="ddoz9j"
JOB_NOT_FOUND

JOB_ALREADY_RUNNING

JOB_CANCELLED
```

Translation

```text id="dtsvcu"
TRANSLATION_FAILED

TRANSLATION_TIMEOUT

INVALID_LANGUAGE
```

Providers

```text id="rn9d3g"
PROVIDER_OFFLINE

MODEL_NOT_FOUND

INVALID_PROVIDER
```

Rendering

```text id="w6rt3v"
RENDER_FAILED

ENCODER_NOT_FOUND

OUTPUT_INVALID
```

Database

```text id="uj1kjt"
DATABASE_ERROR

MIGRATION_FAILED

CONSTRAINT_FAILED
```

Unknown

```text id="wz33je"
UNKNOWN_ERROR
```

Error codes never change after release.

---

# OpenAPI Examples

Every endpoint includes

Successful example

Validation error

Resource not found

Internal server error

Background job response

Examples are automatically tested.

---

# API Deprecation

Deprecated endpoints

* remain functional
* include deprecation warning
* include replacement endpoint

Removal requires

* major API version
* migration guide

---

# Performance Targets

GET

Average

```text id="s2okg0"
< 50 ms
```

POST

Average

```text id="ejhgbh"
< 100 ms
```

Database query

```text id="l7z6xg"
< 10 ms
```

Health endpoint

```text id="jlwm94"
< 20 ms
```

Streaming latency

```text id="dmt0zs"
< 100 ms
```

---

# Security Requirements

All endpoints must

* validate input
* sanitize paths
* reject malformed JSON
* reject oversized payloads
* reject invalid UUIDs

Never trust client input.

---

# API Testing

Required tests

Unit

* Validation
* Serialization
* Error mapping

Integration

* Database
* Queue
* Providers

End-to-end

* Project creation
* Video import
* Queue execution
* Translation
* Rendering

Every endpoint must have automated tests.

---

# OpenAPI CI

Continuous Integration verifies

* OpenAPI generation
* Schema validation
* Broken references
* Duplicate routes
* Missing examples

Build fails if documentation generation fails.

---

# Future Extensions

Reserved resources

```text id="9v9mk6"
/plugins

/users

/workspaces

/glossaries

/cloud

/licenses

/analytics
```

Version 1 must remain compatible.

---

# API Stability Policy

Stable endpoints

No breaking changes.

Experimental endpoints

Must use

```text id="u3a8wa"
/experimental/
```

Experimental APIs are excluded from compatibility guarantees.

---

# Definition of Done

The REST API implementation is complete when

* Every endpoint implemented
* Validation middleware complete
* Logging middleware complete
* Error registry complete
* OpenAPI generated successfully
* Swagger examples complete
* Performance targets met
* Security validation complete
* Integration tests passing
* End-to-end tests passing
* Documentation synchronized

---

# Final Rule

The REST API is a public contract.

Once an endpoint is released, behavior must remain stable within the same API version.

Breaking changes require a new API version and a documented migration path.

This document completes the KhmerDub Studio REST API Specification and serves as the authoritative implementation reference for all backend API development.