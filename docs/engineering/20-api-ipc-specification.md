# 20 API & IPC Specification

> KhmerDub Studio Engineering Handbook Part 20 (Extended)

## Purpose

This document defines the contracts between the React frontend, Electron
main process, and FastAPI backend. All communication must follow these
specifications.

------------------------------------------------------------------------

# Design Principles

-   Versioned APIs
-   Typed payloads
-   Consistent responses
-   Structured errors
-   Event-driven progress
-   Backward compatibility

------------------------------------------------------------------------

# Architecture

``` text
React UI
   │
IPC Client
   │
Electron Main
   │
HTTP/Event Client
   │
FastAPI
```

------------------------------------------------------------------------

# API Versioning

Base path:

``` text
/api/v1
```

Breaking changes require a new major version.

------------------------------------------------------------------------

# Response Format

Successful response:

``` json
{
  "success": true,
  "data": {},
  "meta": {}
}
```

Error response:

``` json
{
  "success": false,
  "error": {
    "code": "JOB_NOT_FOUND",
    "message": "Requested job does not exist.",
    "recoverable": true
  }
}
```

------------------------------------------------------------------------

# REST Endpoints

## Projects

``` text
GET    /projects
POST   /projects
GET    /projects/{id}
PATCH  /projects/{id}
DELETE /projects/{id}
```

------------------------------------------------------------------------

## Videos

``` text
POST /videos/import
GET  /videos/{id}
DELETE /videos/{id}
```

------------------------------------------------------------------------

## Queue

``` text
POST /queue/start
POST /queue/pause
POST /queue/resume
POST /queue/cancel
POST /queue/retry
GET  /queue/status
```

------------------------------------------------------------------------

## Jobs

``` text
GET /jobs
GET /jobs/{id}
GET /jobs/{id}/logs
GET /jobs/{id}/stages
```

------------------------------------------------------------------------

## Providers

``` text
GET /providers
GET /providers/health
POST /providers/test
```

------------------------------------------------------------------------

## Settings

``` text
GET  /settings
PATCH /settings
```

------------------------------------------------------------------------

# IPC Channels

Commands:

``` text
project:create
project:open
project:save
project:close

queue:start
queue:pause
queue:resume
queue:cancel

settings:get
settings:update
```

------------------------------------------------------------------------

# IPC Events

Published events:

``` text
backend.connected
backend.disconnected

queue.updated

job.created
job.started
job.completed
job.failed

stage.started
stage.completed

progress.updated

provider.health
render.completed
```

Events are read-only.

------------------------------------------------------------------------

# Progress Payload

Fields:

-   jobId
-   stage
-   percentage
-   elapsedMs
-   etaMs
-   provider
-   status

------------------------------------------------------------------------

# Validation

Every request validates:

-   Required fields
-   Types
-   File paths
-   UUIDs
-   Enum values
-   Maximum payload size

Reject invalid requests before execution.

------------------------------------------------------------------------

# Authentication

Current:

-   Local desktop
-   No user login

Future:

-   OAuth
-   Team accounts
-   API tokens

------------------------------------------------------------------------

# Streaming

Use Server-Sent Events (SSE) between Electron and FastAPI.

Use IPC events between Electron and React.

Never poll for progress.

------------------------------------------------------------------------

# Error Codes

Examples:

``` text
INVALID_MEDIA
JOB_NOT_FOUND
QUEUE_BUSY
PROVIDER_UNAVAILABLE
MODEL_NOT_FOUND
TRANSLATION_FAILED
RENDER_FAILED
CONFIGURATION_ERROR
```

All codes documented in one registry.

------------------------------------------------------------------------

# Timeouts

Default:

-   API: 30 seconds
-   Health check: 5 seconds
-   Streaming: unlimited while active

Configurable through settings.

------------------------------------------------------------------------

# Rate Limiting

Cloud providers:

-   Respect provider limits
-   Queue requests
-   Retry with exponential backoff

Local providers:

-   Limit concurrent inference
-   Protect GPU memory

------------------------------------------------------------------------

# Logging

Log:

-   Endpoint
-   IPC channel
-   Duration
-   Status
-   Payload size
-   Error code

Never log secrets.

------------------------------------------------------------------------

# OpenAPI

Requirements:

-   Every endpoint documented
-   Examples included
-   Request schema
-   Response schema
-   Error schema

Generate OpenAPI automatically.

------------------------------------------------------------------------

# SDK Generation

Future client SDKs may be generated from OpenAPI.

Targets:

-   TypeScript
-   Python

------------------------------------------------------------------------

# Testing

Required:

-   Contract tests
-   Schema validation
-   IPC tests
-   Streaming tests
-   Error handling tests

------------------------------------------------------------------------

# Review Checklist

-   Endpoint documented
-   Payload validated
-   Errors standardized
-   Events documented
-   OpenAPI updated
-   Tests added

This specification defines the official communication contracts for
KhmerDub Studio.
