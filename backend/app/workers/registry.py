"""Stage registry: resolves a stage name to its pluggable worker."""

from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.stage import StageWorker
from backend.app.workers.test_stage import NoOpStageWorker
from backend.app.workers.validate_worker import ValidateWorker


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
    """Build a registry with a no-op worker for every stage but two.

    ``validate`` and ``extract_audio`` get their real FFmpeg-backed
    workers (ADR-0010); every later stage (Faster-Whisper, Pyannote,
    Ollama, XTTS) still runs the no-op placeholder until Phases 9+ replace
    them one at a time (part 10, Risks).
    """
    registry = StageRegistry()
    for stage in STAGE_ORDER:
        registry.register(NoOpStageWorker(stage))
    registry.register(ValidateWorker())
    registry.register(ExtractAudioWorker())
    return registry
