# docs/specifications/queue/scheduler.md

# Queue Scheduler Specification

Version: 1.0

Status: Active

Owner: Backend Team

---

# Purpose

The Queue Scheduler is responsible for selecting, ordering, dispatching, and monitoring processing jobs.

It is the brain of the execution engine.

The scheduler never performs AI work directly.

Workers execute tasks.

The scheduler coordinates them.

---

# Responsibilities

The scheduler must

* maintain execution order
* dispatch jobs
* monitor workers
* enforce priorities
* allocate resources
* recover interrupted jobs
* persist state
* prevent duplicate execution

---

# High-Level Architecture

```text
Import Videos
        │
        ▼
SQLite Queue
        │
        ▼
Scheduler
        │
 ┌──────┼─────────┐
 ▼      ▼         ▼
Worker Worker Worker
```

The scheduler owns the queue.

Workers own execution.

---

# Scheduler Lifecycle

```text
Application Starts

↓

Load Queue

↓

Recover Interrupted Jobs

↓

Load Resource Manager

↓

Load Workers

↓

Begin Scheduling
```

---

# Scheduler States

Possible states

```text
STOPPED

STARTING

IDLE

RUNNING

PAUSED

STOPPING

ERROR
```

Only one state may exist at any time.

---

# Startup Sequence

1.

Open SQLite

2.

Load unfinished jobs

3.

Validate checkpoints

4.

Recover queue

5.

Start workers

6.

Start scheduling loop

---

# Main Scheduling Loop

The scheduler repeats

```text
Check Queue

↓

Check Resources

↓

Find Next Job

↓

Dispatch Worker

↓

Wait

↓

Repeat
```

The loop never busy waits.

---

# Scheduling Frequency

Idle

Every

```text
1000 ms
```

Running

Every

```text
250 ms
```

Configurable.

---

# Queue Ordering

Default order

Priority

↓

Creation Time

↓

Video Duration

↓

Job ID

Stable ordering is required.

---

# Priority Levels

Highest

```text
CRITICAL
```

Then

```text
HIGH
```

Then

```text
NORMAL
```

Then

```text
LOW
```

Scheduler always selects the highest priority ready job.

---

# Resource Validation

Before dispatching

Check

* CPU usage
* RAM usage
* GPU usage
* VRAM
* Disk space

If insufficient

Delay scheduling.

Never force execution.

---

# Concurrency Rules

Target hardware

RTX 4070 Laptop

8 GB VRAM

Default

```text
1 AI Pipeline

1 Render Pipeline
```

Never run

Two Whisper models simultaneously.

Two XTTS models simultaneously.

Multiple GPU-heavy models simultaneously.

---

# Worker Selection

Workers advertise

* capabilities
* current load
* supported stages

Scheduler selects

Least busy compatible worker.

---

# Dispatch Rules

Dispatch only when

Worker ready

Job ready

Dependencies satisfied

Resources available

Checkpoint valid

---

# Dependencies

Example

Translation

depends on

Transcript

Rendering

depends on

TTS

Export

depends on

Rendering

Scheduler verifies dependency graph.

---

# Progress Updates

Workers publish

```text
Stage

Progress

Duration

ETA

Errors
```

Scheduler persists updates.

---

# Queue Persistence

Persist

* ordering
* priority
* stage
* worker assignment
* retries
* timestamps

Queue survives restart.

---

# Pause

Pause means

Finish current atomic operation.

Save checkpoint.

Release resources.

No new work dispatched.

---

# Resume

Resume means

Reload queue.

Reload workers.

Continue unfinished jobs.

---

# Cancellation

Cancel

Finish current safe operation.

Persist checkpoint.

Mark cancelled.

Release worker.

---

# Failure Handling

If worker crashes

Scheduler

Detect

↓

Reclaim Worker

↓

Reload Job

↓

Resume Checkpoint

No work is lost.

---

# Health Monitoring

Monitor

Worker heartbeat

Queue latency

Dispatch latency

Worker utilization

Scheduler latency

---

# Dead Worker Detection

Heartbeat timeout

Default

```text
30 seconds
```

Worker becomes

OFFLINE

Scheduler reassigns work.

---

# Performance Targets

Dispatch latency

```text
<10 ms
```

Queue lookup

```text
<5 ms
```

Recovery

```text
<2 seconds
```

Scheduler startup

```text
<500 ms
```

---

# Logging

Every scheduling decision records

* timestamp
* selected job
* selected worker
* priority
* dispatch duration
* scheduler state

---

# Metrics

Track

Jobs completed

Jobs failed

Jobs cancelled

Average wait time

Average dispatch time

Average execution time

GPU utilization

Queue throughput

---

# Testing

Required

Scheduler ordering

Priority handling

Pause

Resume

Cancellation

Recovery

Worker failure

Resource limits

Performance

---

# Definition of Done

Scheduler implementation is complete when

* Queue ordering implemented
* Priority scheduling implemented
* Worker dispatch implemented
* Recovery implemented
* Persistence implemented
* Metrics implemented
* Logging implemented
* Tests passing
* Documentation synchronized

---

# Related Specifications

* `job-lifecycle.md`
* `worker-management.md`
* `checkpoint-recovery.md`
* `resource-manager.md`
* `queue-database.md`
* `event-system.md`
* `retry-policy.md`

This specification defines the scheduling engine for KhmerDub Studio and serves as the authoritative reference for queue orchestration.
