"""Pluggable stage-execution framework (part 05 `workers/`; part 10, Worker).

Real pipeline stages (FFmpeg, Faster-Whisper, Pyannote, Ollama, XTTS, ...)
arrive in Phases 7+. This package defines the contract every stage
implements and ships a no-op placeholder so the queue engine and its tests
can exercise the full pipeline shape today.
"""

from backend.app.workers.context import StageContext
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.registry import (
    StageNotRegisteredError,
    StageRegistry,
    default_stage_registry,
)
from backend.app.workers.speaker_detection_worker import SpeakerDetectionWorker
from backend.app.workers.speech_recognition_worker import SpeechRecognitionWorker
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker
from backend.app.workers.test_stage import NoOpStageWorker
from backend.app.workers.translation_worker import TranslationWorker
from backend.app.workers.tts_worker import TtsWorker
from backend.app.workers.validate_worker import ValidateWorker

__all__ = [
    "ExtractAudioWorker",
    "NoOpStageWorker",
    "SpeakerDetectionWorker",
    "SpeechRecognitionWorker",
    "StageContext",
    "StageNotRegisteredError",
    "StageOutcome",
    "StageRegistry",
    "StageResult",
    "StageWorker",
    "TranslationWorker",
    "TtsWorker",
    "ValidateWorker",
    "default_stage_registry",
]
