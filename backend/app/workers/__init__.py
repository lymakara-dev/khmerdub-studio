"""Pluggable stage-execution framework (part 05 `workers/`; part 10, Worker).

Real pipeline stages (FFmpeg, Faster-Whisper, Pyannote, Ollama, XTTS, ...)
arrive in Phases 7+. This package defines the contract every stage
implements and ships a no-op placeholder so the queue engine and its tests
can exercise the full pipeline shape today.
"""

from backend.app.workers.context import StageContext
from backend.app.workers.registry import (
    StageNotRegisteredError,
    StageRegistry,
    default_stage_registry,
)
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker
from backend.app.workers.test_stage import NoOpStageWorker

__all__ = [
    "NoOpStageWorker",
    "StageContext",
    "StageNotRegisteredError",
    "StageOutcome",
    "StageRegistry",
    "StageResult",
    "StageWorker",
    "default_stage_registry",
]
