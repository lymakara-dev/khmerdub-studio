"""Provider-outage retry recovery (ADR-0021 WP-2).

Drives the existing ``RetryPolicy`` end to end through a real
``Scheduler``, rather than the policy's own unit tests (which already
cover ``decide()`` in isolation) — this proves an outage that resolves
partway through actually results in the job completing, and an outage
that never resolves actually exhausts retries and lands the job
``failed``, using the scheduler's real requeue path
(``Scheduler._finish_failed`` -> ``_requeue`` -> next ``_run`` loop
pass), not just the policy function's return value.
"""

import asyncio
from collections.abc import Awaitable, Callable, Generator
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.events import Event, EventBus
from backend.app.application.queue.resource_manager import (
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
from backend.app.domain.value_objects.stage import Stage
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


def _make_waiting_job(video_id: UUID, *, stage: Stage) -> UUID:
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=stage.value,
                priority=10,
            )
        )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def _always_permissive_resource_manager() -> StdlibResourceManager:
    return StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=1_000.0, min_free_disk_bytes=0, min_free_ram_bytes=0
        ),
        monitored_path=Path("."),
    )


class _FlakyWorker(StageWorker):
    """Fails its first ``fail_count`` calls with ``error_code``, then succeeds."""

    def __init__(self, stage: Stage, *, fail_count: int, error_code: str) -> None:
        self.stage = stage
        self._fail_count = fail_count
        self._error_code = error_code
        self.call_count = 0

    async def run(self, context: StageContext) -> StageResult:
        self.call_count += 1
        if self.call_count <= self._fail_count:
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=0,
                error_code=self._error_code,
            )
        return StageResult(outcome=StageOutcome.COMPLETED, duration_ms=0)


def _registry_with(worker: StageWorker) -> StageRegistry:
    """Build a default registry with one stage's worker swapped for ``worker``.

    ``StageRegistry.register(worker)`` takes only the worker and reads its
    ``stage`` attribute itself (confirmed against ``backend/app/workers/
    registry.py`` before writing this test) — it does not take a separate
    stage argument.
    """
    registry = default_stage_registry()
    registry.register(worker)
    return registry


def _make_scheduler(
    registry: StageRegistry, *, max_retries: int
) -> tuple[Scheduler, list[Event]]:
    events: list[Event] = []
    bus = EventBus()
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=registry,
        resource_manager=_always_permissive_resource_manager(),
        retry_policy=RetryPolicy(max_retries),
        ai_concurrency=1,
        render_concurrency=1,
    )
    return scheduler, events


async def _wait_until(predicate: Callable[[], bool], *, timeout: float = 3.0) -> None:
    async def _poll() -> None:
        while not predicate():
            await asyncio.sleep(0.005)

    await asyncio.wait_for(_poll(), timeout=timeout)


async def _run_scheduler(
    scheduler: Scheduler, body: Callable[[], Awaitable[None]]
) -> None:
    await scheduler.start()
    try:
        await body()
    finally:
        await scheduler.stop()


def test_job_completes_after_provider_outage_resolves_within_retry_budget(
    tmp_path: Path,
) -> None:
    """Two outages then a success, with retries to spare, completes the job."""
    video_id = _seed_video(tmp_path)
    job_id = _make_waiting_job(video_id, stage=Stage.TRANSLATION)
    worker = _FlakyWorker(
        Stage.TRANSLATION, fail_count=2, error_code="PROVIDER_UNAVAILABLE"
    )
    registry = _registry_with(worker)
    scheduler, events = _make_scheduler(registry, max_retries=3)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()

            async def _settled() -> bool:
                return _get_job(job_id).status in (
                    JobStatus.COMPLETED.value,
                    JobStatus.FAILED.value,
                )

            # Retries requeue to `waiting`, which does not by itself wake
            # the scheduler again from a test's perspective (the scheduler
            # wakes itself internally on `queue.updated` — verified by
            # reading `_finish_failed`, which calls `self.wake()` via the
            # event publish path is NOT automatic; only `queue.updated` is
            # published, not a `wake()` call). Poll-and-nudge: wake the
            # scheduler once per short interval so a requeued job is
            # picked back up, mirroring how a real caller (e.g. an HTTP
            # request handler publishing `queue.updated`) would.
            async def _poll_and_nudge() -> None:
                while not await _settled():
                    await scheduler.wake()
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(_poll_and_nudge(), timeout=3.0)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job_id)
    assert final.status == JobStatus.COMPLETED.value
    assert worker.call_count == 3

    event_names = [event.name for event in events]
    assert event_names.count("job.failed") == 2
    assert event_names.count("job.completed") == 1


def test_job_fails_permanently_when_provider_outage_exceeds_retry_budget(
    tmp_path: Path,
) -> None:
    """An outage that never resolves exhausts retries and ends the job failed."""
    video_id = _seed_video(tmp_path)
    job_id = _make_waiting_job(video_id, stage=Stage.TRANSLATION)
    worker = _FlakyWorker(
        Stage.TRANSLATION, fail_count=100, error_code="PROVIDER_UNAVAILABLE"
    )
    registry = _registry_with(worker)
    scheduler, events = _make_scheduler(registry, max_retries=2)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()

            async def _settled() -> bool:
                return _get_job(job_id).status == JobStatus.FAILED.value

            async def _poll_and_nudge() -> None:
                while not await _settled():
                    await scheduler.wake()
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(_poll_and_nudge(), timeout=3.0)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    final = _get_job(job_id)
    assert final.status == JobStatus.FAILED.value
    assert final.retry_count == 2
    # 1 original attempt + 2 retries = 3 calls, then the 3rd failure has
    # retry_count(2) == max_retries(2), so RetryPolicy.decide reports
    # should_retry=False and the job stays failed without a 4th attempt.
    assert worker.call_count == 3

    event_names = [event.name for event in events]
    assert event_names.count("job.failed") == 3
    assert "job.completed" not in event_names
