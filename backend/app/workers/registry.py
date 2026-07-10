"""Stage registry: resolves a stage name to its pluggable worker."""

from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
from backend.app.providers import default_provider_registry
from backend.app.workers.audio_alignment_worker import AudioAlignmentWorker
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.rendering_worker import RenderingWorker
from backend.app.workers.speaker_detection_worker import SpeakerDetectionWorker
from backend.app.workers.speech_recognition_worker import SpeechRecognitionWorker
from backend.app.workers.stage import StageWorker
from backend.app.workers.test_stage import NoOpStageWorker
from backend.app.workers.translation_worker import TranslationWorker
from backend.app.workers.tts_worker import TtsWorker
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
    """Build a registry with a no-op worker for every stage but eight.

    ``validate`` and ``extract_audio`` get their real FFmpeg-backed
    workers (ADR-0010), ``speech_recognition`` its real provider-backed
    worker (ADR-0011), ``speaker_detection`` its real diarization-backed
    worker (ADR-0012), ``translation`` its real translation-provider-
    backed worker (ADR-0013), ``tts`` its real TTS-provider-backed worker
    (ADR-0015), ``audio_alignment`` its real FFmpeg-backed worker
    (Phase 15), and ``rendering`` its real FFmpeg-backed worker
    (ADR-0016) — each wired to its registry-resolved provider where one
    applies, construction fully lazy so no model loads here; the final
    ``export`` stage still runs the no-op placeholder until a later
    phase replaces it (part 10, Risks).
    """
    registry = StageRegistry()
    for stage in STAGE_ORDER:
        registry.register(NoOpStageWorker(stage))
    registry.register(ValidateWorker())
    registry.register(ExtractAudioWorker())
    registry.register(
        SpeechRecognitionWorker(default_provider_registry().get_speech())
    )
    registry.register(
        SpeakerDetectionWorker(default_provider_registry().get_diarization())
    )
    registry.register(
        TranslationWorker(default_provider_registry().get_translation())
    )
    registry.register(TtsWorker(default_provider_registry().get_tts()))
    registry.register(AudioAlignmentWorker())
    registry.register(RenderingWorker())
    return registry
