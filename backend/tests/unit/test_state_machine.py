"""Job lifecycle state machine tests (part 10, Job Lifecycle)."""

import pytest

from backend.app.domain.errors import InvalidJobTransitionError
from backend.app.domain.state_machine import ensure_transition, is_legal_transition
from backend.app.domain.value_objects.job_status import JobStatus

LEGAL_TRANSITIONS = [
    (JobStatus.CREATED, JobStatus.VALIDATING),
    (JobStatus.CREATED, JobStatus.CANCELLED),
    (JobStatus.VALIDATING, JobStatus.WAITING),
    (JobStatus.VALIDATING, JobStatus.FAILED),
    (JobStatus.VALIDATING, JobStatus.CANCELLED),
    (JobStatus.WAITING, JobStatus.RUNNING),
    (JobStatus.WAITING, JobStatus.CANCELLED),
    (JobStatus.RUNNING, JobStatus.PAUSED),
    (JobStatus.RUNNING, JobStatus.COMPLETED),
    (JobStatus.RUNNING, JobStatus.FAILED),
    (JobStatus.RUNNING, JobStatus.CANCELLED),
    (JobStatus.RUNNING, JobStatus.WAITING),
    (JobStatus.PAUSED, JobStatus.WAITING),
    (JobStatus.PAUSED, JobStatus.CANCELLED),
    (JobStatus.FAILED, JobStatus.WAITING),
    (JobStatus.FAILED, JobStatus.CANCELLED),
]

ILLEGAL_TRANSITIONS = [
    (JobStatus.CREATED, JobStatus.RUNNING),
    (JobStatus.CREATED, JobStatus.WAITING),
    (JobStatus.CREATED, JobStatus.COMPLETED),
    (JobStatus.VALIDATING, JobStatus.RUNNING),
    (JobStatus.WAITING, JobStatus.PAUSED),
    (JobStatus.WAITING, JobStatus.COMPLETED),
    (JobStatus.WAITING, JobStatus.FAILED),
    (JobStatus.PAUSED, JobStatus.RUNNING),
    (JobStatus.PAUSED, JobStatus.COMPLETED),
    (JobStatus.FAILED, JobStatus.RUNNING),
    (JobStatus.FAILED, JobStatus.COMPLETED),
    (JobStatus.COMPLETED, JobStatus.WAITING),
    (JobStatus.CANCELLED, JobStatus.WAITING),
]


@pytest.mark.parametrize(("current", "target"), LEGAL_TRANSITIONS)
def test_legal_transitions_are_accepted(current: JobStatus, target: JobStatus) -> None:
    """Every transition in the part 10 lifecycle table is accepted."""
    assert is_legal_transition(current, target) is True
    assert ensure_transition(current, target) == target


@pytest.mark.parametrize(("current", "target"), ILLEGAL_TRANSITIONS)
def test_illegal_transitions_are_rejected(
    current: JobStatus, target: JobStatus
) -> None:
    """Transitions outside the table raise a domain error, not silently no-op."""
    assert is_legal_transition(current, target) is False
    with pytest.raises(InvalidJobTransitionError) as excinfo:
        ensure_transition(current, target)
    assert excinfo.value.current == current.value
    assert excinfo.value.target == target.value


@pytest.mark.parametrize("terminal", [JobStatus.COMPLETED, JobStatus.CANCELLED])
def test_terminal_statuses_have_no_outgoing_transitions(terminal: JobStatus) -> None:
    """Completed and cancelled jobs can never transition again."""
    for target in JobStatus:
        if target is terminal:
            continue
        assert is_legal_transition(terminal, target) is False
