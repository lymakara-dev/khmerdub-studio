"""Scheduler integration tests: priority, concurrency, retry, persistence.

Uses a real (migrated, temp-file) SQLite database exactly like
``test_repositories.py`` so every assertion reflects what actually landed
in storage, not an in-memory stand-in.
"""

import asyncio
from collections.abc import Awaitable, Callable, Generator
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.events import Event, EventBus
from backend.app.application.queue.resource_manager import (
    GpuResourceManager,
    ResourceStatus,
    ResourceThresholds,
    StdlibResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.application.queue.scheduler import Scheduler
from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.priority import Priority
from backend.app.domain.value_objects.stage import STAGE_ORDER, PipelineKind, Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)
from backend.app.workers import (
    StageContext,
    StageOutcome,
    StageRegistry,
    StageResult,
    StageWorker,
    default_stage_registry,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[None]:
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "queue.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield None
    dispose_database()


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id.

    ``source_path`` points at a real, readable file under ``tmp_path``
    (Phase 8, ADR-0010): the real ``ValidateWorker`` now sits in
    ``default_stage_registry()`` and confirms the source file actually
    exists, so a placeholder path like the pre-Phase-8 fixture would fail
    every test that runs the default registry starting from
    ``Stage.VALIDATE``. ``audio_codec`` is left ``None`` (the ``Video``
    default) so the real ``ExtractAudioWorker`` skips ffmpeg work entirely
    for these scheduler-focused tests.
    """
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _make_waiting_job(video_id: UUID, *, priority: Priority = Priority.NORMAL) -> Job:
    """Persist a job that is already ``waiting`` at the first stage."""
    with session_scope() as session:
        return SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.VALIDATE.value,
                priority=int(priority),
            )
        )


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def _always_permissive_resource_manager() -> StdlibResourceManager:
    return StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=1_000.0,
            min_free_disk_bytes=0,
            min_free_ram_bytes=0,
        ),
        monitored_path=Path("."),
    )


def _make_scheduler(
    *,
    registry: StageRegistry | None = None,
    ai_concurrency: int = 1,
    render_concurrency: int = 1,
    max_retries: int = 3,
) -> tuple[Scheduler, list[Event]]:
    events: list[Event] = []
    bus = EventBus()
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=registry or default_stage_registry(),
        resource_manager=_always_permissive_resource_manager(),
        retry_policy=RetryPolicy(max_retries),
        ai_concurrency=ai_concurrency,
        render_concurrency=render_concurrency,
    )
    return scheduler, events


async def _wait_until(
    predicate: Callable[[], bool], *, timeout: float = 2.0
) -> None:
    """Poll a predicate until true; a test-only synchronization helper.

    The production scheduler never busy-waits (it blocks on
    ``asyncio.Condition``); this bounded poll only exists so tests can
    observe when a background asyncio task has finished its work.
    """

    async def _poll() -> None:
        while not predicate():
            await asyncio.sleep(0.005)

    await asyncio.wait_for(_poll(), timeout=timeout)


class _GateWorker(StageWorker):
    """A stage worker that blocks until released, for concurrency tests."""

    def __init__(
        self,
        stage: Stage,
        *,
        outcome: StageOutcome = StageOutcome.COMPLETED,
        error_code: str | None = None,
    ) -> None:
        self.stage = stage
        self._outcome = outcome
        self._error_code = error_code
        self.started = asyncio.Event()
        self.gate = asyncio.Event()

    async def run(self, context: StageContext) -> StageResult:
        self.started.set()
        await self.gate.wait()
        return StageResult(
            outcome=self._outcome, duration_ms=0, error_code=self._error_code
        )


class _AlwaysFailWorker(StageWorker):
    """A stage worker that always fails with a configured error code."""

    def __init__(self, stage: Stage, error_code: str) -> None:
        self.stage = stage
        self._error_code = error_code

    async def run(self, context: StageContext) -> StageResult:
        return StageResult(
            outcome=StageOutcome.FAILED, duration_ms=0, error_code=self._error_code
        )


async def _run_scheduler(
    scheduler: Scheduler, body: Callable[[], Awaitable[None]]
) -> None:
    """Start the scheduler, run ``body``, then stop it cleanly."""
    await scheduler.start()
    try:
        await body()
    finally:
        await scheduler.stop()


def test_full_pipeline_run_persists_every_stage_and_completes(
    tmp_path: Path,
) -> None:
    """A job runs all nine stages (two real, seven no-op) and completes."""
    video_id = _seed_video(tmp_path)
    job = _make_waiting_job(video_id)
    scheduler, events = _make_scheduler()

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await _wait_until(lambda: _get_job(job.id).status == "completed")

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job.id)
    assert final.status == JobStatus.COMPLETED.value
    assert final.progress == 100.0

    with session_scope() as session:
        checkpoints = SqliteJobRepository(session).list_checkpoints(job.id)
    completed_stages = {
        checkpoint.stage for checkpoint in checkpoints if checkpoint.completed
    }
    assert completed_stages == {stage.value for stage in STAGE_ORDER}

    event_names = [event.name for event in events]
    assert event_names.count("job.started") == 1
    assert event_names.count("job.completed") == 1
    assert event_names.count("stage.started") == len(STAGE_ORDER)
    assert event_names.count("stage.completed") == len(STAGE_ORDER)


def test_scheduler_emits_render_completed_once_on_export_stage_success(
    tmp_path: Path,
) -> None:
    """A full run emits ``render.completed`` exactly once, with the payload.

    Race-free (Phase 6's lesson): the test waits on the
    ``render.completed`` event itself, then on the terminal
    ``job.completed`` — after which no further stage can emit — before
    asserting the exactly-once count. Exactly one emission across nine
    successful stages also proves the eight non-export completions never
    trigger it.
    """
    video_id = _seed_video(tmp_path)
    job = _make_waiting_job(video_id)
    scheduler, events = _make_scheduler()

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await _wait_until(
                lambda: any(event.name == "render.completed" for event in events)
            )
            await _wait_until(
                lambda: any(event.name == "job.completed" for event in events)
            )

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    render_completed = [
        event for event in events if event.name == "render.completed"
    ]
    assert len(render_completed) == 1
    assert render_completed[0].payload == {
        "jobId": str(job.id),
        "videoId": str(video_id),
    }
    # emitted at export-stage completion, i.e. before the job's terminal event
    event_names = [event.name for event in events]
    assert event_names.index("render.completed") < event_names.index(
        "job.completed"
    )


def test_scheduler_never_emits_render_completed_when_export_stage_fails(
    tmp_path: Path,
) -> None:
    """A failing export stage produces no ``render.completed`` event."""
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.EXPORT.value,
                priority=int(Priority.NORMAL),
            )
        )
    registry = default_stage_registry()
    registry.register(_AlwaysFailWorker(Stage.EXPORT, "EXPORT_FAILED"))
    scheduler, events = _make_scheduler(registry=registry)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await _wait_until(
                lambda: any(event.name == "job.failed" for event in events)
            )

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job.id)
    assert final.status == JobStatus.FAILED.value
    assert final.error_code == "EXPORT_FAILED"
    assert final.retry_count == 0  # EXPORT_FAILED is non-retryable (ADR-0018)
    assert not any(event.name == "render.completed" for event in events)


def test_scheduler_selects_highest_priority_job_first(tmp_path: Path) -> None:
    """With one AI slot, the higher-priority waiting job starts first."""
    video_id = _seed_video(tmp_path)
    low = _make_waiting_job(video_id, priority=Priority.LOW)
    high = _make_waiting_job(video_id, priority=Priority.HIGH)
    scheduler, events = _make_scheduler(ai_concurrency=1)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await _wait_until(lambda: _get_job(low.id).status == "completed")

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    started_order = [
        event.payload["jobId"] for event in events if event.name == "job.started"
    ]
    assert started_order == [str(high.id), str(low.id)]


def test_ai_concurrency_limit_is_enforced(tmp_path: Path) -> None:
    """A second AI-pipeline job never starts while the AI slot is full."""
    video_id = _seed_video(tmp_path)
    first = _make_waiting_job(video_id)
    second = _make_waiting_job(video_id)
    gate_worker = _GateWorker(Stage.VALIDATE)
    registry = StageRegistry()
    registry.register(gate_worker)
    for stage in STAGE_ORDER:
        if stage is not Stage.VALIDATE:
            registry.register(default_stage_registry().get(stage))
    scheduler, _events = _make_scheduler(registry=registry, ai_concurrency=1)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await gate_worker.started.wait()
            # The first job now occupies the only AI slot; the second must
            # still be waiting, never started.
            assert scheduler.running_job_ids(PipelineKind.AI) == {first.id}
            assert _get_job(second.id).status == JobStatus.WAITING.value
            gate_worker.gate.set()
            await _wait_until(lambda: _get_job(first.id).status == "completed")
            await _wait_until(lambda: _get_job(second.id).status == "completed")

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())


def test_ai_and_render_pipelines_run_concurrently(tmp_path: Path) -> None:
    """An AI-stage job and a render-stage job occupy independent slots."""
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        ai_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.VALIDATE.value,
                priority=int(Priority.NORMAL),
            )
        )
        render_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.RENDERING.value,
                priority=int(Priority.NORMAL),
            )
        )

    ai_gate = _GateWorker(Stage.VALIDATE)
    render_gate = _GateWorker(Stage.RENDERING)
    registry = default_stage_registry()
    registry.register(ai_gate)
    registry.register(render_gate)
    scheduler, _events = _make_scheduler(registry=registry)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await ai_gate.started.wait()
            await render_gate.started.wait()
            assert scheduler.running_job_ids(PipelineKind.AI) == {ai_job.id}
            assert scheduler.running_job_ids(PipelineKind.RENDER) == {render_job.id}
            ai_gate.gate.set()
            render_gate.gate.set()
            await _wait_until(lambda: _get_job(ai_job.id).status == "completed")
            await _wait_until(lambda: _get_job(render_job.id).status == "completed")

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())


def test_retryable_failure_requeues_until_max_retries_then_fails(
    tmp_path: Path,
) -> None:
    """A retryable failure requeues automatically, then fails permanently."""
    video_id = _seed_video(tmp_path)
    job = _make_waiting_job(video_id)
    registry = default_stage_registry()
    registry.register(_AlwaysFailWorker(Stage.VALIDATE, "TIMEOUT"))
    scheduler, events = _make_scheduler(registry=registry, max_retries=2)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            # Each retryable failure bounces "failed" -> "waiting" again, so
            # polling job status directly can observe a transient "failed"
            # that is about to be requeued. The third "job.failed" event is
            # the one attempt that is never followed by a requeue (retries
            # are exhausted), making it the race-free terminal signal.
            await _wait_until(
                lambda: sum(1 for event in events if event.name == "job.failed") == 3
            )

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job.id)
    assert final.status == JobStatus.FAILED.value
    assert final.retry_count == 2
    assert final.error_code == "TIMEOUT"

    failed_events = [event for event in events if event.name == "job.failed"]
    # One failure per attempt: the original try plus two retries.
    assert len(failed_events) == 3


def test_non_retryable_failure_fails_immediately_without_retry(tmp_path: Path) -> None:
    """Invalid media/configuration errors never requeue (part 10)."""
    video_id = _seed_video(tmp_path)
    job = _make_waiting_job(video_id)
    registry = default_stage_registry()
    registry.register(_AlwaysFailWorker(Stage.VALIDATE, "INVALID_MEDIA"))
    scheduler, events = _make_scheduler(registry=registry, max_retries=5)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            await _wait_until(lambda: _get_job(job.id).status == "failed")

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job.id)
    assert final.status == JobStatus.FAILED.value
    assert final.retry_count == 0
    assert final.error_code == "INVALID_MEDIA"
    assert [event for event in events if event.name == "job.failed"]
    assert not any(
        event.name == "queue.updated" and event.payload.get("event") == "resumed"
        for event in events
    )


def test_render_pipeline_delays_when_resource_manager_denies_capacity(
    tmp_path: Path,
) -> None:
    """A render-stage job stays waiting while the resource manager denies it."""
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        render_job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.RENDERING.value,
                priority=int(Priority.NORMAL),
            )
        )

    class _DenyRenderResourceManager(StdlibResourceManager):
        def check_render_capacity(self) -> ResourceStatus:
            return ResourceStatus(ok=False, reason="simulated resource pressure")

    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=default_stage_registry(),
        resource_manager=_DenyRenderResourceManager(
            ResourceThresholds(
                max_cpu_load_ratio=1_000.0, min_free_disk_bytes=0, min_free_ram_bytes=0
            ),
            monitored_path=Path("."),
        ),
        retry_policy=RetryPolicy(3),
    )

    async def scenario() -> None:
        await scheduler.start()
        try:
            await scheduler.wake()
            await asyncio.sleep(0.05)
            assert _get_job(render_job.id).status == JobStatus.WAITING.value
            assert scheduler.running_job_ids(PipelineKind.RENDER) == set()
        finally:
            await scheduler.stop()

    asyncio.run(scenario())


class _DenyGpuResourceManager(GpuResourceManager):
    """A GPU manager that always reports no headroom."""

    def has_capacity(self) -> bool:
        return False


def test_ai_pipeline_delays_when_gpu_resource_manager_denies_capacity(
    tmp_path: Path,
) -> None:
    """An AI-stage job stays waiting while the GPU resource manager denies it.

    ADR-0020: the AI slot was previously ungated by any resource check at
    all; this proves the scheduler actually consults
    ``gpu_resource_manager`` for it, not just the pre-existing render-slot
    CPU/RAM/disk gate.
    """
    video_id = _seed_video(tmp_path)
    job = _make_waiting_job(video_id)

    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=default_stage_registry(),
        resource_manager=_always_permissive_resource_manager(),
        gpu_resource_manager=_DenyGpuResourceManager(),
        retry_policy=RetryPolicy(3),
    )

    async def scenario() -> None:
        await scheduler.start()
        try:
            await scheduler.wake()
            await asyncio.sleep(0.05)
            assert _get_job(job.id).status == JobStatus.WAITING.value
            assert scheduler.running_job_ids(PipelineKind.AI) == set()
        finally:
            await scheduler.stop()

    asyncio.run(scenario())


def test_render_pipeline_also_gated_by_gpu_resource_manager(
    tmp_path: Path,
) -> None:
    """A render-stage job stays waiting when GPU denies, even with headroom
    elsewhere.

    ADR-0020: GPU/VRAM gates BOTH slots now — the render slot's
    pre-existing CPU/RAM/disk gate alone is no longer sufficient to admit
    a job when the (new) GPU/VRAM gate denies it.
    """
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        render_job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.RENDERING.value,
                priority=int(Priority.NORMAL),
            )
        )

    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=default_stage_registry(),
        resource_manager=_always_permissive_resource_manager(),
        gpu_resource_manager=_DenyGpuResourceManager(),
        retry_policy=RetryPolicy(3),
    )

    async def scenario() -> None:
        await scheduler.start()
        try:
            await scheduler.wake()
            await asyncio.sleep(0.05)
            assert _get_job(render_job.id).status == JobStatus.WAITING.value
            assert scheduler.running_job_ids(PipelineKind.RENDER) == set()
        finally:
            await scheduler.stop()

    asyncio.run(scenario())
