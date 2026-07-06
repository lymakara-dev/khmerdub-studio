"""Execution context handed to a stage worker."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from backend.app.domain.value_objects.stage import Stage


@dataclass(frozen=True, slots=True)
class StageContext:
    """Everything a stage worker needs to run and report progress.

    ``report_progress`` accepts a fraction of *this stage's* completion
    (``0.0`` to ``1.0``); the scheduler combines it with the job's overall
    stage position before publishing ``progress.updated`` (part 20,
    Progress Payload). ``is_cancelled`` lets a real, long-running stage
    check cooperatively for a pending cancellation; this phase's scheduler
    only acts on cancellation between stages, so no shipped worker needs to
    call it, but the seam exists for Phase 7+ stages that do real I/O.
    """

    job_id: UUID
    stage: Stage
    attempt: int
    report_progress: Callable[[float], None]
    is_cancelled: Callable[[], bool]
