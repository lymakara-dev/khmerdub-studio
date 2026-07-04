# 10 Queue System

> KhmerDub Studio Engineering Handbook Part 10 of 16

## Purpose

The queue engine coordinates every long-running task in KhmerDub Studio.
It guarantees reliable batch processing, resumable execution,
predictable resource usage, and recovery after unexpected shutdowns.

------------------------------------------------------------------------

# Design Goals

-   Process 100+ videos
-   Survive application restart
-   Resume from checkpoints
-   Prevent GPU overload
-   Support pause, resume, cancel, retry
-   Persist every state transition

------------------------------------------------------------------------

# Queue Architecture

``` text
Import
   │
Waiting Queue
   │
Scheduler
   │
Resource Manager
   │
Worker
   │
Checkpoint
   │
Next Stage
```

------------------------------------------------------------------------

# Job Lifecycle

``` text
CREATED
 ↓
VALIDATING
 ↓
WAITING
 ↓
RUNNING
 ↓
PAUSED
 ↓
RESUMED
 ↓
COMPLETED

FAILED
CANCELLED
```

Every transition is stored in SQLite.

------------------------------------------------------------------------

# Job Model

Each job stores:

-   Job ID
-   Project ID
-   Source file
-   Current stage
-   Status
-   Priority
-   Progress
-   Retry count
-   Error details
-   Created time
-   Updated time

------------------------------------------------------------------------

# Processing Stages

1.  Validate
2.  Extract Audio
3.  Speech Recognition
4.  Speaker Detection
5.  Translation
6.  Khmer TTS
7.  Audio Alignment
8.  Rendering
9.  Export

Checkpoint after each stage.

------------------------------------------------------------------------

# Scheduler

Responsibilities:

-   Select next job
-   Enforce concurrency limits
-   Respect priorities
-   Resume interrupted jobs
-   Balance CPU and GPU usage

Default execution:

-   One AI pipeline
-   One render pipeline when resources permit

------------------------------------------------------------------------

# Priority Levels

-   Critical
-   High
-   Normal
-   Low

Higher priority jobs are selected first.

------------------------------------------------------------------------

# Resource Manager

Monitor:

-   CPU
-   RAM
-   GPU
-   VRAM
-   Disk space

Delay scheduling when thresholds are exceeded.

------------------------------------------------------------------------

# Persistence

Persist:

-   Queue
-   Checkpoints
-   Progress
-   Worker ownership
-   Errors
-   Metrics

Recovery begins automatically at startup.

------------------------------------------------------------------------

# Retry Policy

Retry:

-   Temporary network failures
-   Provider rate limits
-   Timeouts

Maximum retries configurable.

Do not retry invalid media or configuration errors.

------------------------------------------------------------------------

# Pause and Resume

Pause:

-   Finish current atomic operation
-   Save checkpoint
-   Release resources

Resume:

-   Reload checkpoint
-   Continue from next incomplete stage

------------------------------------------------------------------------

# Cancellation

Cancellation:

-   Stop current stage safely
-   Persist partial results
-   Mark job as cancelled
-   Release locks

------------------------------------------------------------------------

# Progress Reporting

Track:

-   Percentage
-   Current stage
-   Elapsed time
-   Estimated remaining time
-   Active provider
-   Current worker

Broadcast updates through the event bus.

------------------------------------------------------------------------

# Worker Coordination

Workers never communicate directly.

Communication occurs through:

-   Events
-   Queue database
-   Shared contracts

------------------------------------------------------------------------

# Batch Processing

Support:

-   Drag-and-drop import
-   Folder import
-   Recursive directory scan
-   Duplicate detection

Optional automatic start.

------------------------------------------------------------------------

# Failure Recovery

Application startup:

1.  Detect unfinished jobs
2.  Validate checkpoints
3.  Restore queue
4.  Resume eligible jobs

Generate a recovery report.

------------------------------------------------------------------------

# Monitoring

Expose:

-   Queue length
-   Jobs completed
-   Jobs failed
-   Average stage duration
-   GPU utilization
-   Throughput
-   Success rate

------------------------------------------------------------------------

# Performance Guidelines

-   Avoid busy waiting.
-   Cache metadata.
-   Stream progress.
-   Limit concurrent GPU inference.
-   Batch lightweight operations.

------------------------------------------------------------------------

# Testing

Required:

-   Scheduler tests
-   Retry tests
-   Recovery tests
-   Pause/resume tests
-   Cancellation tests
-   Persistence tests

------------------------------------------------------------------------

# Future Enhancements

-   Multiple GPU scheduling
-   Remote workers
-   Distributed queue
-   Cluster execution
-   Cloud rendering nodes

------------------------------------------------------------------------

# Review Checklist

-   State transitions persisted
-   Checkpoints verified
-   Recovery tested
-   Retry policy implemented
-   Resource limits respected
-   Metrics recorded
-   Documentation updated

The queue engine is the backbone of KhmerDub Studio and must prioritize
correctness, resilience, and predictable execution over maximum
throughput.
