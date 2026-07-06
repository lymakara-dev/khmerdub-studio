"""Queue read use cases."""

from uuid import UUID

from backend.app.application.errors import JobNotFoundError
from backend.app.domain.entities.job import Job, StageCheckpoint
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope


def get_job(job_id: UUID) -> Job:
    """Return the stored job with the supplied identifier."""
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    if job is None:
        raise JobNotFoundError(job_id)
    return job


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
