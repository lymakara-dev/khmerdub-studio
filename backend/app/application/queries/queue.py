"""Queue read use cases."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from backend.app.application.errors import JobNotFoundError
from backend.app.application.queue.engine import get_scheduler
from backend.app.domain.entities.job import Job, RenderJob, StageCheckpoint
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import PipelineKind
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope


def get_job(job_id: UUID) -> Job:
    """Return the stored job with the supplied identifier."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    if job is None:
        raise JobNotFoundError(job_id)
    return job


def list_jobs(status: str | None = None) -> list[Job]:
    """Return every job, or only those in ``status``, ordered by creation time.

    Backs ``GET /api/v1/jobs`` (part 20), which lists the whole queue and
    optionally filters by the ADR-0008 status vocabulary.
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        if status is None:
            return repository.list_all()
        return repository.list_by_status(status)


def list_jobs_by_status(status: str) -> list[Job]:
    """Return jobs in the given status ordered by creation time."""
    with session_scope() as session:
        return SqliteJobRepository(session).list_by_status(status)


def list_waiting_jobs() -> list[Job]:
    """Return waiting jobs in scheduler selection order."""
    with session_scope() as session:
        return SqliteJobRepository(session).list_waiting()


def list_job_checkpoints(job_id: UUID) -> list[StageCheckpoint]:
    """Return a job's stage checkpoints ordered by creation time."""
    with session_scope() as session:
        return SqliteJobRepository(session).list_checkpoints(job_id)


def list_job_render_jobs(job_id: UUID) -> list[RenderJob]:
    """Return a job's render records ordered by creation time.

    Backs ``GET /jobs/{id}/render-jobs`` (ADR-0016). Raises
    :class:`JobNotFoundError` if ``job_id`` does not reference an existing
    job. A job whose ``rendering`` stage hasn't completed yet legitimately
    has zero rows — that is a normal empty list, not an error. Metadata
    only: the rendered MP4's bytes are never read here (ADR-0016
    deliberately does not reuse ADR-0010's base64 convention).
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        job_exists = repository.get(job_id) is not None
        render_jobs = repository.list_render_jobs(job_id) if job_exists else []
    if not job_exists:
        raise JobNotFoundError(job_id)
    return render_jobs


@dataclass(frozen=True, slots=True)
class QueueStatus:
    """A snapshot of queue occupancy for ``GET /api/v1/queue/status`` (part 20)."""

    counts_by_status: dict[str, int]
    running_job_ids: dict[str, tuple[UUID, ...]]
    waiting_count: int


def get_queue_status() -> QueueStatus:
    """Summarize job counts by status and which jobs occupy running slots."""
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        counts = {
            status.value: len(repository.list_by_status(status.value))
            for status in JobStatus
        }
    scheduler = get_scheduler()
    running = {
        kind.value: tuple(scheduler.running_job_ids(kind)) for kind in PipelineKind
    }
    return QueueStatus(
        counts_by_status=counts,
        running_job_ids=running,
        waiting_count=counts[JobStatus.WAITING.value],
    )


@dataclass(frozen=True, slots=True)
class JobLogEntry:
    """One synthesized entry in a job's log history."""

    timestamp: datetime
    level: str
    stage: str | None
    message: str


def _timestamp(value: datetime | None) -> datetime:
    """Coerce a persisted-but-typed-optional timestamp to a concrete value.

    Checkpoints and jobs returned from the repository are always freshly
    loaded rows, whose ``created_at``/``updated_at`` columns are never
    null; the ``None`` branch only exists for not-yet-persisted domain
    instances built in memory, which never reach this function.
    """
    return value if value is not None else datetime.min


def list_job_logs(job_id: UUID) -> list[JobLogEntry]:
    """Build a job's log history from its checkpoints and terminal error.

    Phase 6 has no per-job persisted log stream: ``app.domain.entities.log``
    is a global structured-event store with no ``job_id`` column, and no
    stage worker writes to it. Rather than add new persistence out of
    WP-2's scope, this synthesizes ``GET /jobs/{id}/logs`` (part 20) from
    data WP-1 already persists — stage checkpoints, plus the job's own
    error fields when it ended in failure (judgment call, reported to the
    lead).
    """
    job = get_job(job_id)
    checkpoints = list_job_checkpoints(job_id)
    entries = [
        JobLogEntry(
            timestamp=_timestamp(checkpoint.updated_at or checkpoint.created_at),
            level="info",
            stage=checkpoint.stage,
            message=(
                f"Stage {checkpoint.stage} completed in {checkpoint.duration_ms}ms"
                if checkpoint.completed
                else f"Stage {checkpoint.stage} recorded"
            ),
        )
        for checkpoint in checkpoints
    ]
    if job.error_code is not None:
        entries.append(
            JobLogEntry(
                timestamp=_timestamp(job.updated_at),
                level="error",
                stage=job.stage,
                message=job.error_message or job.error_code,
            )
        )
    return entries
