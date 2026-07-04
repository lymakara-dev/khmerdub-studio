# 12 Electron IPC

> KhmerDub Studio Engineering Handbook Part 12 of 16

## Purpose

This document defines communication between the Electron desktop
application and the FastAPI backend. All requests must flow through
secure, typed IPC channels. The renderer must never access Node.js or
the operating system directly.

------------------------------------------------------------------------

# Architecture

``` text
React Renderer
      │
      ▼
Preload API
      │
      ▼
Electron Main Process
      │
      ▼
Backend Client
      │
      ▼
FastAPI
```

------------------------------------------------------------------------

# Process Responsibilities

## Renderer

Responsibilities:

-   Render UI
-   Display progress
-   Collect user input
-   Manage local UI state

Never:

-   Read arbitrary files
-   Spawn processes
-   Execute FFmpeg
-   Call Python directly

------------------------------------------------------------------------

## Preload

Expose a minimal, typed API.

Example methods:

-   openProject()
-   importVideos()
-   startQueue()
-   pauseQueue()
-   resumeQueue()
-   cancelJob()
-   getSettings()

Do not expose Electron or Node globals.

------------------------------------------------------------------------

## Main Process

Responsibilities:

-   Window lifecycle
-   Native dialogs
-   File associations
-   Backend lifecycle
-   IPC routing
-   Auto update
-   Single-instance lock

------------------------------------------------------------------------

## Backend Client

Responsibilities:

-   HTTP requests
-   Streaming events
-   Retry transient failures
-   Timeout handling
-   Authentication (future)

------------------------------------------------------------------------

# IPC Design Rules

-   One channel per action.
-   Use request/response for commands.
-   Use events for progress.
-   Validate every payload.
-   Return structured errors.

------------------------------------------------------------------------

# Channel Naming

``` text
project:open
project:create
project:close

queue:start
queue:pause
queue:resume
queue:cancel

settings:get
settings:update

logs:stream
progress:subscribe
```

Use lowercase kebab-case after the namespace.

------------------------------------------------------------------------

# Payload Validation

Validate:

-   Required fields
-   Data types
-   Paths
-   File existence
-   Enumerations

Reject invalid payloads before reaching the backend.

------------------------------------------------------------------------

# Event Streaming

Events:

-   queue.updated
-   job.started
-   stage.changed
-   progress.updated
-   render.completed
-   render.failed
-   backend.connected
-   backend.disconnected

The renderer subscribes once during startup.

------------------------------------------------------------------------

# File Dialogs

Supported:

-   Open Project
-   Import Videos
-   Export Folder
-   Save Project

Always use native dialogs from the main process.

------------------------------------------------------------------------

# Error Model

Every IPC error includes:

-   code
-   message
-   details
-   recoverable

Do not expose stack traces to users.

------------------------------------------------------------------------

# Security

-   contextIsolation enabled
-   sandbox enabled
-   nodeIntegration disabled
-   validate IPC sender
-   whitelist exposed APIs
-   sanitize file paths

------------------------------------------------------------------------

# Backend Startup

Sequence:

1.  Launch Electron
2.  Start FastAPI backend
3.  Wait for health check
4.  Load project
5.  Enable UI actions

If backend startup fails, display a recovery dialog.

------------------------------------------------------------------------

# Shutdown

Order:

1.  Stop queue
2.  Flush logs
3.  Save checkpoints
4.  Close backend
5.  Exit Electron

------------------------------------------------------------------------

# Logging

Record:

-   IPC latency
-   Failed calls
-   Event counts
-   Backend reconnects
-   Dialog operations

------------------------------------------------------------------------

# Testing

Required:

-   IPC contract tests
-   Preload API tests
-   Main process tests
-   Renderer integration tests
-   Backend connectivity tests

------------------------------------------------------------------------

# Review Checklist

-   Typed API
-   Payload validation
-   Secure preload
-   No direct Node access
-   Errors standardized
-   Events documented
-   Tests added

This specification governs all desktop communication within KhmerDub
Studio.
