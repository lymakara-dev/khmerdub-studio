"""Startup recovery (part 10, Failure Recovery).

Runs once at process startup, after migrations and before the scheduler
starts consuming the queue (wired into ``app.main``'s lifespan). Detects
jobs left ``running`` or ``validating`` by an unclean shutdown,
reconciles each one's stage against its stage checkpoints (the source of
truth for what actually completed), and restores it so the scheduler
resumes from the first incomplete stage.
"""

import logging
from dataclasses import dataclass, replace
from uuid import UUID

from backend.app.domain.state_machine import ensure_transition
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import STAGE_ORDER
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RecoveryReport:
    """What startup recovery found and did (part 10: "Generate a recovery report")."""

    interrupted_job_ids: tuple[UUID, ...]
    resumed_job_ids: tuple[UUID, ...]
    completed_job_ids: tuple[UUID, ...]
    checkpoint_corrections: tuple[str, ...]


def _resolve_resume_index(
    job_id: UUID, job_stage: str, repository: SqliteJobRepository
) -> tuple[int, str | None]:
    """Return the checkpoint-derived resume index, validated against ``job_stage``.

    The job's own ``stage`` column is the fast path; completed checkpoints
    are the source of truth (part 10: "Validate checkpoints"), so a
    disagreement means the column lagged behind an unclean shutdown.
    """
    completed_stages = {
        checkpoint.stage
        for checkpoint in repository.list_checkpoints(job_id)
        if checkpoint.completed
    }
    resume_index = 0
    for index, stage in enumerate(STAGE_ORDER):
        if stage.value in completed_stages:
            resume_index = index + 1

    correction: str | None = None
    resolved_stage = (
        STAGE_ORDER[resume_index].value
        if resume_index < len(STAGE_ORDER)
        else STAGE_ORDER[-1].value
    )
    if resolved_stage != job_stage:
        correction = (
            f"job {job_id}: stage column said {job_stage!r}, checkpoints "
            f"resolve to {resolved_stage!r}"
        )
    return resume_index, correction


def run_startup_recovery() -> RecoveryReport:
    """Detect, validate, and restore jobs interrupted by an unclean stop."""
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        interrupted = repository.list_unfinished()
        resumed: list[UUID] = []
        completed: list[UUID] = []
        corrections: list[str] = []

        for job in interrupted:
            resume_index, correction = _resolve_resume_index(
                job.id, job.stage, repository
            )
            if correction is not None:
                corrections.append(correction)

            if resume_index >= len(STAGE_ORDER):
                # Every stage checkpointed complete but the job never
                # advanced past `running`: it finished, the shutdown just
                # landed before the final status write.
                target = ensure_transition(JobStatus(job.status), JobStatus.COMPLETED)
                repository.save(
                    replace(
                        job,
                        status=target.value,
                        stage=STAGE_ORDER[-1].value,
                        progress=100.0,
                    )
                )
                completed.append(job.id)
                continue

            target = ensure_transition(JobStatus(job.status), JobStatus.WAITING)
            repository.save(
                replace(job, status=target.value, stage=STAGE_ORDER[resume_index].value)
            )
            resumed.append(job.id)

    report = RecoveryReport(
        interrupted_job_ids=tuple(job.id for job in interrupted),
        resumed_job_ids=tuple(resumed),
        completed_job_ids=tuple(completed),
        checkpoint_corrections=tuple(corrections),
    )
    LOGGER.info(
        "Startup recovery: %d interrupted, %d resumed, %d completed, "
        "%d checkpoint corrections",
        len(report.interrupted_job_ids),
        len(report.resumed_job_ids),
        len(report.completed_job_ids),
        len(report.checkpoint_corrections),
    )
    for correction in report.checkpoint_corrections:
        LOGGER.warning("Startup recovery checkpoint correction: %s", correction)
    return report
