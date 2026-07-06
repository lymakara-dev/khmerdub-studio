"""Queue write use cases: the engine's own API surface (WP-2 calls these).

``create_job`` exists for tests/dev only: Phase 6 has no real pipeline
input yet (Video Import is Phase 7; TASKS.md, Phase 6 Risks). Every other
function delegates to the live ``Scheduler`` so pause/resume/cancel/retry
take effect against whatever is actually running, not just the database
row.
"""

import asyncio
import logging
from dataclasses import replace
from uuid import UUID

from backend.app.application.errors import JobNotFoundError
from backend.app.application.queue.engine import get_event_bus, get_scheduler
from backend.app.domain.entities.job import Job
from backend.app.domain.state_machine import ensure_transition
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.priority import Priority
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


def create_job(video_id: UUID, priority: Priority = Priority.NORMAL) -> Job:
    """Create a job for a video. Dev/test only until Phase 7 feeds the queue."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.CREATED.value,
                stage=Stage.VALIDATE.value,
                priority=int(priority),
            )
        )
    LOGGER.info("Job created: %s (priority=%s)", job.id, priority.name)
    get_event_bus().publish("job.created", {"jobId": str(job.id), "status": job.status})
    return job


def _queue_after_validation(job_id: UUID) -> Job:
    """Move a created job through validating into waiting.

    Phase 6 ships before Phase 7 supplies real media to validate, so
    validation here is a pass-through: every created job reaches
    ``waiting`` immediately (judgment call — reported to the lead; real
    validation logic arrives with Phase 7's video pipeline).
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        job = repository.get(job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        validating = ensure_transition(JobStatus(job.status), JobStatus.VALIDATING)
        job = repository.save(replace(job, status=validating.value))
        waiting = ensure_transition(JobStatus(job.status), JobStatus.WAITING)
        return repository.save(replace(job, status=waiting.value))


async def enqueue_job(job_id: UUID) -> Job:
    """Submit a created job for validation and queueing."""
    job = await asyncio.to_thread(_queue_after_validation, job_id)
    LOGGER.info("Job queued: %s", job.id)
    get_event_bus().publish("queue.updated", {"jobId": str(job.id)})
    await get_scheduler().wake()
    return job


async def request_pause(job_id: UUID) -> None:
    """Ask a running job to pause once its current stage finishes."""
    await get_scheduler().request_pause(job_id)
    LOGGER.info("Job pause requested: %s", job_id)


async def request_resume(job_id: UUID) -> Job:
    """Resume a paused job (paused -> waiting; ADR-0008's resumed event)."""
    job = await get_scheduler().request_resume(job_id)
    LOGGER.info("Job resumed: %s", job_id)
    return job


async def request_cancel(job_id: UUID) -> None:
    """Cancel a job: immediately if queued, cooperatively if running."""
    await get_scheduler().request_cancel(job_id)
    LOGGER.info("Job cancel requested: %s", job_id)


async def request_retry(job_id: UUID) -> Job:
    """Manually requeue a failed job regardless of error classification."""
    job = await get_scheduler().request_retry(job_id)
    LOGGER.info("Job retried: %s", job_id)
    return job
