"""No-op stage worker: the placeholder pipeline and the test fixture.

Real stages arrive in Phases 7+ (part 10, Risks: "the engine ships with a
pluggable stage registry exercised by a test stage"). This worker never
performs real I/O and never sleeps for wall-clock time, so tests stay
deterministic and fast; ``duration_ms`` is only the *reported* duration
recorded on the checkpoint, not a real delay.
"""

import asyncio

from backend.app.domain.value_objects.stage import Stage
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker


class NoOpStageWorker(StageWorker):
    """Immediately completes (or fails, if configured) a single stage."""

    def __init__(
        self,
        stage: Stage,
        *,
        duration_ms: int = 0,
        outcome: StageOutcome = StageOutcome.COMPLETED,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        self.stage = stage
        self._duration_ms = duration_ms
        self._outcome = outcome
        self._error_code = error_code
        self._error_message = error_message

    async def run(self, context: StageContext) -> StageResult:
        """Report full progress and return the configured outcome."""
        # Yield control once so concurrent jobs interleave realistically
        # without any real wall-clock delay (deterministic tests).
        await asyncio.sleep(0)
        context.report_progress(1.0)
        return StageResult(
            outcome=self._outcome,
            duration_ms=self._duration_ms,
            error_code=self._error_code,
            error_message=self._error_message,
        )
