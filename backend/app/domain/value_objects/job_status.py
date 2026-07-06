"""Job lifecycle status vocabulary (ADR-0008)."""

from enum import StrEnum


class JobStatus(StrEnum):
    """Canonical job status strings stored in ``jobs.status``.

    RESUMED is deliberately absent: ADR-0008 records it as an event, not a
    stored state — resuming a job transitions ``PAUSED`` back to
    ``WAITING`` and is published on the event bus instead.
    """

    CREATED = "created"
    VALIDATING = "validating"
    WAITING = "waiting"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_STATUSES: frozenset[JobStatus] = frozenset(
    {JobStatus.COMPLETED, JobStatus.CANCELLED}
)
