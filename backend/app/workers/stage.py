"""Stage worker contract."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum

from backend.app.domain.value_objects.stage import Stage
from backend.app.workers.context import StageContext


class StageOutcome(StrEnum):
    """How a stage run ended.

    A worker never reports cancellation itself: this phase's scheduler
    only acts on a pending cancellation between stages (cooperative
    cancellation, documented in ``app.application.queue.scheduler``), so a
    running stage always finishes as completed or failed.
    """

    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class StageResult:
    """The outcome of one stage run, ready to become a checkpoint row."""

    outcome: StageOutcome
    duration_ms: int
    provider: str | None = None
    metadata_json: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class StageWorker(ABC):
    """A pluggable, single-stage unit of work (part 05, `workers/`).

    Concrete workers set ``stage`` to the ADR-0008 stage they implement and
    register themselves with a ``StageRegistry``.
    """

    stage: Stage

    @abstractmethod
    async def run(self, context: StageContext) -> StageResult:
        """Execute the stage and return its outcome.

        Implementations must not raise for expected failures (provider
        errors, invalid media, timeouts): report them via
        ``StageResult(outcome=StageOutcome.FAILED, error_code=...)`` so the
        retry policy can classify them. Raising is reserved for
        programming errors.
        """
