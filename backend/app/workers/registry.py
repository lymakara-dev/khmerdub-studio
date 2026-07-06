"""Stage registry: resolves a stage name to its pluggable worker."""

from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
from backend.app.workers.stage import StageWorker
from backend.app.workers.test_stage import NoOpStageWorker


class StageNotRegisteredError(Exception):
    """Raised when the scheduler needs a worker no one registered."""

    def __init__(self, stage: Stage) -> None:
        super().__init__(f"No worker registered for stage {stage.value!r}")
        self.stage = stage


class StageRegistry:
    """Looks up the worker responsible for each pipeline stage."""

    def __init__(self) -> None:
        self._workers: dict[Stage, StageWorker] = {}

    def register(self, worker: StageWorker) -> None:
        """Register (or replace) the worker for its declared stage."""
        self._workers[worker.stage] = worker

    def get(self, stage: Stage) -> StageWorker:
        """Return the worker registered for ``stage``."""
        try:
            return self._workers[stage]
        except KeyError as error:
            raise StageNotRegisteredError(stage) from error


def default_stage_registry() -> StageRegistry:
    """Build a registry with a no-op worker for every stage.

    Real pipeline stages (FFmpeg, Faster-Whisper, Pyannote, Ollama, XTTS)
    arrive in Phases 7+; until then the engine runs the full nine-stage
    shape with placeholders so the scheduler, checkpoints, and events can
    be exercised today (part 10, Risks).
    """
    registry = StageRegistry()
    for stage in STAGE_ORDER:
        registry.register(NoOpStageWorker(stage))
    return registry
