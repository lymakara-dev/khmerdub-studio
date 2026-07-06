"""Job lifecycle state machine (part 10, Job Lifecycle; ADR-0008 vocabulary).

Pure domain logic: no framework or persistence imports. Every legal
transition below is derived from part 10's lifecycle diagram and its
Pause/Resume, Cancellation, Retry Policy, and Failure Recovery sections.

Transition table
-----------------
====================  ================================================
From                  To
====================  ================================================
created               validating, cancelled
validating             waiting, failed, cancelled
waiting               running, cancelled
running               paused, completed, failed, cancelled, waiting
paused                waiting, cancelled
failed                waiting, cancelled
completed             (terminal)
cancelled             (terminal)
====================  ================================================

Two entries are judgment calls beyond a literal reading of part 10 and are
called out for lead review:

* ``created -> cancelled``: part 10 does not say whether a job can be
  cancelled before validation starts. Cancellation is described as a
  general safety valve ("stop current stage safely ... release locks"),
  so a job that never left ``created`` is allowed to be abandoned the
  same way any other non-terminal job is.
* ``running -> waiting``: part 10's Failure Recovery section describes
  "restore the queue" and "resume eligible jobs" as steps distinct from
  retry/failure handling. A job interrupted by a crash while ``running``
  did not fail (no error occurred) and cannot still be ``running`` (the
  process is gone), so recovery re-queues it directly. This transition is
  only ever driven by the startup-recovery use case, never by ordinary
  pause/cancel/retry code paths.

``resumed`` is not a status: ADR-0008 records it as an event only,
published when ``paused -> waiting`` occurs.
"""

from backend.app.domain.errors import InvalidJobTransitionError
from backend.app.domain.value_objects.job_status import JobStatus

_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.CREATED: frozenset({JobStatus.VALIDATING, JobStatus.CANCELLED}),
    JobStatus.VALIDATING: frozenset(
        {JobStatus.WAITING, JobStatus.FAILED, JobStatus.CANCELLED}
    ),
    JobStatus.WAITING: frozenset({JobStatus.RUNNING, JobStatus.CANCELLED}),
    JobStatus.RUNNING: frozenset(
        {
            JobStatus.PAUSED,
            JobStatus.COMPLETED,
            JobStatus.FAILED,
            JobStatus.CANCELLED,
            JobStatus.WAITING,
        }
    ),
    JobStatus.PAUSED: frozenset({JobStatus.WAITING, JobStatus.CANCELLED}),
    JobStatus.FAILED: frozenset({JobStatus.WAITING, JobStatus.CANCELLED}),
    JobStatus.COMPLETED: frozenset(),
    JobStatus.CANCELLED: frozenset(),
}


def is_legal_transition(current: JobStatus, target: JobStatus) -> bool:
    """Return whether a job may move from ``current`` to ``target``."""
    return target in _TRANSITIONS[current]


def ensure_transition(current: JobStatus, target: JobStatus) -> JobStatus:
    """Return ``target`` if the transition is legal, else raise.

    Callers persist the returned status; the check and the persisted value
    always agree, so a caller cannot accidentally skip validation.
    """
    if not is_legal_transition(current, target):
        raise InvalidJobTransitionError(current.value, target.value)
    return target
