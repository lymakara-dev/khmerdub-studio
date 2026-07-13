"""Low-disk-space scheduling gate (ADR-0021 WP-2).

``StdlibResourceManager.check_render_capacity()`` (ADR-0020) already
gates the render pipeline slot on real ``shutil.disk_usage`` free-space
checks — but nothing in the suite drove this end to end through a real
``Scheduler`` with a job that actually reaches the render slot. These
tests do that: a job seeded directly at ``Stage.RENDERING`` (skipping
the eight upstream no-op-registry stages so the test isolates the
render-slot gate specifically), run against a resource manager whose
threshold the test controls.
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
from backend.app.domain.value_objects.stage import PipelineKind, Stage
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
from backend.app.workers import default_stage_registry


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


def _make_render_stage_job(video_id: UUID) -> UUID:
    """Persist a job already waiting at the render stage."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.RENDERING.value,
                priority=10,
            )
        )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def _resource_manager(*, min_free_disk_bytes: int) -> StdlibResourceManager:
    return StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=1_000.0,
            min_free_disk_bytes=min_free_disk_bytes,
            min_free_ram_bytes=0,
        ),
        monitored_path=Path("."),
    )


def _make_scheduler(
    resource_manager: StdlibResourceManager,
) -> tuple[Scheduler, list[Event]]:
    events: list[Event] = []
    bus = EventBus()
    bus.subscribe(events.append)
    scheduler = Scheduler(
        event_bus=bus,
        stage_registry=default_stage_registry(),
        resource_manager=resource_manager,
        retry_policy=RetryPolicy(max_retries=3),
        ai_concurrency=1,
        render_concurrency=1,
    )
    return scheduler, events


async def _run_scheduler(
    scheduler: Scheduler, body: Callable[[], Awaitable[None]]
) -> None:
    await scheduler.start()
    try:
        await body()
    finally:
        await scheduler.stop()


def test_render_job_stays_waiting_when_disk_space_is_below_threshold(
    tmp_path: Path,
) -> None:
    """An impossible disk threshold means the render slot never admits the job."""
    video_id = _seed_video(tmp_path)
    job_id = _make_render_stage_job(video_id)
    # 1 exabyte free-disk requirement: no real machine satisfies this, so
    # `_check_disk` always reports failure without depending on this test
    # runner's actual free disk space.
    resource_manager = _resource_manager(min_free_disk_bytes=10**18)
    scheduler, _events = _make_scheduler(resource_manager)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            # No terminal signal to await (the job is meant to never
            # start) — a short bounded sleep is the correct tool here,
            # not `_wait_until`, which has nothing true to poll for.
            await asyncio.sleep(0.2)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    stalled = _get_job(job_id)
    assert stalled.status == JobStatus.WAITING.value
    assert job_id not in scheduler.running_job_ids(PipelineKind.RENDER)


def test_render_job_starts_once_disk_space_is_above_threshold(
    tmp_path: Path,
) -> None:
    """Control case: a trivially-satisfiable threshold lets the job proceed."""
    video_id = _seed_video(tmp_path)
    job_id = _make_render_stage_job(video_id)
    resource_manager = _resource_manager(min_free_disk_bytes=0)
    scheduler, events = _make_scheduler(resource_manager)

    async def scenario() -> None:
        async def body() -> None:
            await scheduler.wake()
            deadline = asyncio.get_event_loop().time() + 2.0
            while _get_job(job_id).status == JobStatus.WAITING.value:
                if asyncio.get_event_loop().time() > deadline:
                    raise AssertionError("job never left waiting")
                await asyncio.sleep(0.005)

        await _run_scheduler(scheduler, body)

    asyncio.run(scenario())

    started = _get_job(job_id)
    assert started.status != JobStatus.WAITING.value
    event_names = [event.name for event in events]
    assert "job.started" in event_names
