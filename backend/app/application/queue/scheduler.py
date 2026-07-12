"""Priority scheduler and per-job stage executor.

Part 10, Scheduler: "Select next job. Enforce concurrency limits. Respect
priorities. Resume interrupted jobs. Balance CPU and GPU usage." Default
execution is one AI-pipeline job and one render-pipeline job at a time
(part 10, Priority Levels / Scheduler); each pipeline kind gets its own
concurrency limit. As of ADR-0020, BOTH slots are additionally gated by
GPU/VRAM headroom (``gpu_resource_manager``) — NVENC rendering and every
AI-stage provider compete for the same physical GPU's VRAM — and the
render slot keeps its pre-existing CPU/RAM/disk gate
(``resource_manager``; see ``app.application.queue.resource_manager``).

The run loop never busy-waits: it blocks on an ``asyncio.Condition`` and
only wakes when scheduling state could have changed (a job becomes
waiting, a running job finishes, or pause/resume/cancel/retry is
requested). DB access stays synchronous (matching the rest of this sync
SQLAlchemy backend) but every blocking call is wrapped in
``asyncio.to_thread`` so it never stalls the event loop that FastAPI (and
WP-2's SSE stream) also runs on.

Pause and cancellation are cooperative between stages only (checked
before a stage starts, never while one is in flight): part 10 defines
pause as "finish current atomic operation, save checkpoint, release
resources," and this phase's brief accepts the same cooperative model for
cancellation. A stage worker is expected to run to completion once
started.

ADR-0020 also adds a second, independent background loop this class
owns: a periodic idle-unload tick (``_idle_unload_loop``) that calls
``ProviderIdleUnloader.unload_idle()`` on a fixed interval, releasing a
provider's model after genuine idle time. It is a second asyncio task,
not a second source of truth for job state — it never touches job rows
or scheduling decisions, only provider lifecycle, and its own start/stop
is tied to this scheduler's own ``start()``/``stop()``.
"""

import asyncio
import contextlib
import logging
import time
from dataclasses import dataclass, replace
from uuid import UUID

from backend.app.application.errors import JobNotFoundError
from backend.app.application.events import EventBus
from backend.app.application.queue.progress import ProgressPayload
from backend.app.application.queue.provider_idle_unloader import ProviderIdleUnloader
from backend.app.application.queue.resource_manager import (
    AlwaysAvailableGpuResourceManager,
    GpuResourceManager,
    ResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.domain.entities.job import Job, StageCheckpoint
from backend.app.domain.state_machine import ensure_transition
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import (
    STAGE_ORDER,
    PipelineKind,
    Stage,
    next_stage,
    pipeline_kind_for_stage,
)
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope
from backend.app.workers.context import StageContext
from backend.app.workers.registry import StageRegistry
from backend.app.workers.stage import StageOutcome, StageResult

LOGGER = logging.getLogger(__name__)

_TOTAL_STAGES = len(STAGE_ORDER)


@dataclass(slots=True)
class _JobControl:
    """Cooperative pause/cancel flags checked between stages."""

    pause_requested: bool = False
    cancel_requested: bool = False


class Scheduler:
    """Selects, starts, and executes jobs under the part 10 concurrency rules."""

    def __init__(
        self,
        *,
        event_bus: EventBus,
        stage_registry: StageRegistry,
        resource_manager: ResourceManager,
        retry_policy: RetryPolicy,
        gpu_resource_manager: GpuResourceManager | None = None,
        provider_idle_unloader: ProviderIdleUnloader | None = None,
        provider_idle_check_interval_seconds: float = 30.0,
        ai_concurrency: int = 1,
        render_concurrency: int = 1,
    ) -> None:
        self._event_bus = event_bus
        self._registry = stage_registry
        self._resource_manager = resource_manager
        # Permissive default (judgment call): existing callers/tests that
        # construct a ``Scheduler`` without an explicit GPU manager keep
        # their pre-ADR-0020 behavior unchanged; production wiring
        # (``app.application.queue.engine``) always supplies a real
        # ``TorchGpuResourceManager``.
        self._gpu_resource_manager = gpu_resource_manager or (
            AlwaysAvailableGpuResourceManager()
        )
        self._provider_idle_unloader = provider_idle_unloader
        self._provider_idle_check_interval_seconds = (
            provider_idle_check_interval_seconds
        )
        self._retry_policy = retry_policy
        self._limits: dict[PipelineKind, int] = {
            PipelineKind.AI: ai_concurrency,
            PipelineKind.RENDER: render_concurrency,
        }
        self._running: dict[PipelineKind, set[UUID]] = {
            PipelineKind.AI: set(),
            PipelineKind.RENDER: set(),
        }
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._controls: dict[UUID, _JobControl] = {}
        self._started_at: dict[UUID, float] = {}
        self._completed_stage_count: dict[UUID, int] = {}
        self._condition = asyncio.Condition()
        self._dirty = True
        self._stopping = False
        self._loop_task: asyncio.Task[None] | None = None
        self._idle_unload_task: asyncio.Task[None] | None = None

    # -- lifecycle ---------------------------------------------------

    async def start(self) -> None:
        """Start the background scheduling loop (idempotent)."""
        if self._loop_task is not None:
            return
        self._stopping = False
        self._loop_task = asyncio.create_task(self._run())
        if self._provider_idle_unloader is not None:
            self._idle_unload_task = asyncio.create_task(self._idle_unload_loop())

    async def stop(self) -> None:
        """Stop the loop and cancel every in-flight job's asyncio task.

        Called on process shutdown. Running jobs are cancelled at the
        asyncio level, not transitioned to the domain ``cancelled``
        status: the process is exiting, and the last completed checkpoint
        is exactly what startup recovery resumes from next time.
        """
        self._stopping = True
        async with self._condition:
            self._condition.notify_all()
        if self._loop_task is not None:
            await self._loop_task
            self._loop_task = None
        if self._idle_unload_task is not None:
            self._idle_unload_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._idle_unload_task
            self._idle_unload_task = None
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def _idle_unload_loop(self) -> None:
        """Poll ``ProviderIdleUnloader.unload_idle()`` on a fixed interval.

        A second asyncio task (not a second source of truth, module
        docstring): it never reads or writes job state, only provider
        lifecycle, and is started/stopped alongside the scheduler's own
        run loop.
        """
        assert self._provider_idle_unloader is not None
        while True:
            await asyncio.sleep(self._provider_idle_check_interval_seconds)
            if self._stopping:
                return
            await self._provider_idle_unloader.unload_idle()

    async def wake(self) -> None:
        """Notify the loop that scheduling state may have changed."""
        async with self._condition:
            self._dirty = True
            self._condition.notify_all()

    def running_job_ids(self, kind: PipelineKind) -> frozenset[UUID]:
        """Return the jobs currently occupying a pipeline's concurrency slots."""
        return frozenset(self._running[kind])

    # -- run loop ------------------------------------------------------

    async def _run(self) -> None:
        while True:
            async with self._condition:
                await self._condition.wait_for(lambda: self._stopping or self._dirty)
                if self._stopping:
                    return
                self._dirty = False
            await self._schedule_ready_jobs()

    async def _schedule_ready_jobs(self) -> None:
        """Fill every free concurrency slot with the highest-priority job.

        GPU/VRAM headroom gates BOTH slots (ADR-0020: NVENC rendering and
        every AI-stage provider compete for the same physical GPU's
        VRAM); the render slot additionally keeps its pre-existing
        CPU/RAM/disk gate. Both checks are memoized for the duration of
        this pass (computed at most once each) since resource readings
        don't meaningfully change mid-pass and the underlying calls are
        real syscalls/CUDA queries, not free.
        """
        free = {
            kind: self._limits[kind] - len(self._running[kind]) for kind in PipelineKind
        }
        if free[PipelineKind.AI] <= 0 and free[PipelineKind.RENDER] <= 0:
            return
        render_status = None
        gpu_has_capacity: bool | None = None
        waiting = await asyncio.to_thread(self._list_waiting)
        for job in waiting:
            if free[PipelineKind.AI] <= 0 and free[PipelineKind.RENDER] <= 0:
                break
            kind = pipeline_kind_for_stage(Stage(job.stage))
            if free[kind] <= 0:
                continue
            if gpu_has_capacity is None:
                gpu_has_capacity = self._gpu_resource_manager.has_capacity()
            if not gpu_has_capacity:
                LOGGER.info(
                    "Delaying %s pipeline job %s: GPU/VRAM headroom unavailable",
                    kind.value,
                    job.id,
                )
                continue
            if kind is PipelineKind.RENDER:
                if render_status is None:
                    render_status = self._resource_manager.check_render_capacity()
                if not render_status.ok:
                    LOGGER.info(
                        "Delaying render pipeline job %s: %s",
                        job.id,
                        render_status.reason,
                    )
                    continue
            free[kind] -= 1
            await self._start_job(job, kind)

    def _list_waiting(self) -> list[Job]:
        with session_scope() as session:
            return SqliteJobRepository(session).list_waiting()

    # -- starting a job --------------------------------------------------

    async def _start_job(self, job: Job, kind: PipelineKind) -> None:
        # Register the control flags before any await so a concurrent
        # pause/cancel request can never observe a "running" job with no
        # control entry yet.
        control = _JobControl()
        self._controls[job.id] = control
        started = await asyncio.to_thread(self._transition_to_running, job)
        self._running[kind].add(started.id)
        self._started_at[started.id] = time.monotonic()
        self._completed_stage_count[started.id] = STAGE_ORDER.index(
            Stage(started.stage)
        )
        self._event_bus.publish(
            "job.started", {"jobId": str(started.id), "status": started.status}
        )
        self._event_bus.publish("queue.updated", {"jobId": str(started.id)})
        self._tasks[started.id] = asyncio.create_task(self._execute_job(started, kind))

    def _transition_to_running(self, job: Job) -> Job:
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            target = ensure_transition(JobStatus(job.status), JobStatus.RUNNING)
            return repository.save(replace(job, status=target.value))

    # -- executing a job's stages -----------------------------------------

    async def _execute_job(self, job: Job, kind: PipelineKind) -> None:
        try:
            await self._run_stages(job)
        finally:
            self._running[kind].discard(job.id)
            self._controls.pop(job.id, None)
            self._started_at.pop(job.id, None)
            self._completed_stage_count.pop(job.id, None)
            self._tasks.pop(job.id, None)
            await self.wake()

    async def _run_stages(self, job: Job) -> None:
        current = job
        while True:
            control = self._controls[current.id]
            if control.cancel_requested:
                await self._finish_cancelled(current)
                return
            if control.pause_requested:
                await self._finish_paused(current)
                return

            stage = Stage(current.stage)
            worker = self._registry.get(stage)
            if self._provider_idle_unloader is not None:
                self._provider_idle_unloader.mark_started(stage)
            self._event_bus.publish(
                "stage.started", {"jobId": str(current.id), "stage": stage.value}
            )
            try:
                result = await worker.run(self._make_context(current, stage))
            finally:
                if self._provider_idle_unloader is not None:
                    self._provider_idle_unloader.mark_finished(stage)
            if result.outcome is StageOutcome.FAILED:
                await self._finish_failed(current, result)
                return

            current = await asyncio.to_thread(
                self._checkpoint_stage, current, stage, result
            )
            self._completed_stage_count[current.id] = STAGE_ORDER.index(stage) + 1
            self._event_bus.publish(
                "stage.completed", {"jobId": str(current.id), "stage": stage.value}
            )
            if stage is Stage.EXPORT:
                # The export stage completing means the dubbed deliverable
                # set is fully materialized — part 20's `render.completed`
                # SSE event, emitted scheduler-side (ADR-0018: NOT via a
                # StageContext seam; ADR-0016's reasoning stands). The
                # video id comes from the Job row already in hand.
                self._event_bus.publish(
                    "render.completed",
                    {
                        "jobId": str(current.id),
                        "videoId": str(current.video_id),
                    },
                )
            self._publish_progress(current)

            upcoming = next_stage(stage)
            if upcoming is None:
                await self._finish_completed(current)
                return
            current = replace(current, stage=upcoming.value)

    def _make_context(self, job: Job, stage: Stage) -> StageContext:
        control = self._controls[job.id]
        completed_before = STAGE_ORDER.index(stage)

        def report_progress(fraction: float) -> None:
            bounded = max(0.0, min(1.0, fraction))
            percentage = ((completed_before + bounded) / _TOTAL_STAGES) * 100.0
            self._event_bus.publish(
                "progress.updated",
                ProgressPayload(
                    job_id=job.id,
                    stage=stage.value,
                    percentage=percentage,
                    elapsed_ms=self._elapsed_ms(job.id),
                    eta_ms=None,
                    provider=None,
                    status=job.status,
                ).to_event_payload(),
            )

        def is_cancelled() -> bool:
            return control.cancel_requested

        return StageContext(
            job_id=job.id,
            stage=stage,
            attempt=job.retry_count + 1,
            report_progress=report_progress,
            is_cancelled=is_cancelled,
        )

    def _checkpoint_stage(self, job: Job, stage: Stage, result: StageResult) -> Job:
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            repository.save_checkpoint(
                StageCheckpoint(
                    job_id=job.id,
                    stage=stage.value,
                    completed=True,
                    duration_ms=result.duration_ms,
                    metadata_json=result.metadata_json,
                )
            )
            upcoming = next_stage(stage)
            progress = ((STAGE_ORDER.index(stage) + 1) / _TOTAL_STAGES) * 100.0
            updated = replace(
                job, stage=(upcoming or stage).value, progress=progress
            )
            return repository.save(updated)

    def _elapsed_ms(self, job_id: UUID) -> int:
        started_at = self._started_at.get(job_id)
        if started_at is None:
            return 0
        return int((time.monotonic() - started_at) * 1000)

    def _publish_progress(self, job: Job) -> None:
        completed_stages = self._completed_stage_count.get(job.id, 0)
        elapsed_ms = self._elapsed_ms(job.id)
        eta_ms: int | None = None
        if 0 < completed_stages < _TOTAL_STAGES:
            remaining = _TOTAL_STAGES - completed_stages
            eta_ms = int((elapsed_ms / completed_stages) * remaining)
        self._event_bus.publish(
            "progress.updated",
            ProgressPayload(
                job_id=job.id,
                stage=job.stage,
                percentage=job.progress,
                elapsed_ms=elapsed_ms,
                eta_ms=eta_ms,
                provider=None,
                status=job.status,
            ).to_event_payload(),
        )

    # -- terminal transitions --------------------------------------------

    def _requeue(self, job: Job) -> Job:
        """Move a job back to ``waiting`` (paused/failed -> waiting)."""
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            target = ensure_transition(JobStatus(job.status), JobStatus.WAITING)
            return repository.save(replace(job, status=target.value))

    def _mark_cancelled(self, job: Job) -> Job:
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            target = ensure_transition(JobStatus(job.status), JobStatus.CANCELLED)
            return repository.save(replace(job, status=target.value))

    def _mark_paused(self, job: Job) -> Job:
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            target = ensure_transition(JobStatus(job.status), JobStatus.PAUSED)
            return repository.save(replace(job, status=target.value))

    def _mark_failed(self, job: Job, result: StageResult) -> Job:
        with session_scope() as session:
            repository = SqliteJobRepository(session)
            decision = self._retry_policy.decide(job.retry_count, result.error_code)
            target = ensure_transition(JobStatus(job.status), JobStatus.FAILED)
            updated = replace(
                job,
                status=target.value,
                error_code=result.error_code,
                error_message=result.error_message,
                retry_count=(
                    job.retry_count + 1 if decision.should_retry else job.retry_count
                ),
            )
            return repository.save(updated)

    async def _finish_completed(self, job: Job) -> None:
        def _apply() -> Job:
            with session_scope() as session:
                repository = SqliteJobRepository(session)
                target = ensure_transition(JobStatus(job.status), JobStatus.COMPLETED)
                return repository.save(
                    replace(job, status=target.value, progress=100.0)
                )

        completed = await asyncio.to_thread(_apply)
        self._event_bus.publish(
            "job.completed", {"jobId": str(completed.id), "status": completed.status}
        )
        self._event_bus.publish("queue.updated", {"jobId": str(completed.id)})

    async def _finish_failed(self, job: Job, result: StageResult) -> None:
        failed = await asyncio.to_thread(self._mark_failed, job, result)
        self._event_bus.publish(
            "job.failed",
            {
                "jobId": str(failed.id),
                "status": failed.status,
                "errorCode": result.error_code,
            },
        )
        decision = self._retry_policy.decide(job.retry_count, result.error_code)
        if decision.should_retry:
            requeued = await asyncio.to_thread(self._requeue, failed)
            self._event_bus.publish("queue.updated", {"jobId": str(requeued.id)})
        else:
            self._event_bus.publish("queue.updated", {"jobId": str(failed.id)})

    async def _finish_cancelled(self, job: Job) -> None:
        cancelled = await asyncio.to_thread(self._mark_cancelled, job)
        self._event_bus.publish("queue.updated", {"jobId": str(cancelled.id)})

    async def _finish_paused(self, job: Job) -> None:
        paused = await asyncio.to_thread(self._mark_paused, job)
        self._event_bus.publish("queue.updated", {"jobId": str(paused.id)})

    # -- external control surface (used by the application commands) -----

    def _get_job(self, job_id: UUID) -> Job | None:
        with session_scope() as session:
            return SqliteJobRepository(session).get(job_id)

    async def request_pause(self, job_id: UUID) -> None:
        """Ask a running job to pause once its current stage finishes."""
        job = await asyncio.to_thread(self._get_job, job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        ensure_transition(JobStatus(job.status), JobStatus.PAUSED)
        control = self._controls.get(job_id)
        if control is None:
            raise RuntimeError(
                f"Job {job_id} reports status running with no scheduler "
                "control entry (internal invariant violation)"
            )
        control.pause_requested = True

    async def request_cancel(self, job_id: UUID) -> None:
        """Cancel a job: immediately if only queued, cooperatively if running."""
        job = await asyncio.to_thread(self._get_job, job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        if JobStatus(job.status) is JobStatus.RUNNING:
            ensure_transition(JobStatus.RUNNING, JobStatus.CANCELLED)
            control = self._controls.get(job_id)
            if control is None:
                raise RuntimeError(
                    f"Job {job_id} reports status running with no scheduler "
                    "control entry (internal invariant violation)"
                )
            control.cancel_requested = True
            return
        cancelled = await asyncio.to_thread(self._mark_cancelled, job)
        self._event_bus.publish("queue.updated", {"jobId": str(cancelled.id)})
        await self.wake()

    async def request_resume(self, job_id: UUID) -> Job:
        """Resume a paused job (paused -> waiting; ADR-0008's resumed event)."""
        job = await asyncio.to_thread(self._get_job, job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        resumed = await asyncio.to_thread(self._requeue, job)
        self._event_bus.publish(
            "queue.updated", {"jobId": str(resumed.id), "event": "resumed"}
        )
        await self.wake()
        return resumed

    async def request_retry(self, job_id: UUID) -> Job:
        """Manually requeue a failed job, bypassing error classification.

        Distinct from the automatic requeue in ``_finish_failed``: an
        explicit user retry (part 20's ``/queue/retry``) is allowed from
        ``failed`` unconditionally, subject only to the state machine's
        legal-transition check (judgment call — reported to the lead).
        """
        job = await asyncio.to_thread(self._get_job, job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        retried = await asyncio.to_thread(self._requeue, job)
        self._event_bus.publish("queue.updated", {"jobId": str(retried.id)})
        await self.wake()
        return retried
