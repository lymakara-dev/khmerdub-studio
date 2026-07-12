"""Stage registry: resolves a stage name to its pluggable worker."""

from backend.app.domain.value_objects.stage import Stage
from backend.app.providers import ProviderRegistry, default_provider_registry
from backend.app.workers.audio_alignment_worker import AudioAlignmentWorker
from backend.app.workers.export_worker import ExportWorker
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.rendering_worker import RenderingWorker
from backend.app.workers.speaker_detection_worker import SpeakerDetectionWorker
from backend.app.workers.speech_recognition_worker import SpeechRecognitionWorker
from backend.app.workers.stage import StageWorker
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


def default_stage_registry(
    provider_registry: ProviderRegistry | None = None,
) -> StageRegistry:
    """Build a registry with a real worker for every one of the nine stages.

    ``validate`` and ``extract_audio`` get their real FFmpeg-backed
    workers (ADR-0010), ``speech_recognition`` its real provider-backed
    worker (ADR-0011), ``speaker_detection`` its real diarization-backed
    worker (ADR-0012), ``translation`` its real translation-provider-
    backed worker (ADR-0013), ``tts`` its real TTS-provider-backed worker
    (ADR-0015), ``audio_alignment`` its real FFmpeg-backed worker
    (Phase 15), ``rendering`` its real FFmpeg-backed worker (ADR-0016),
    and ``export`` its real subtitle-generating worker (ADR-0018) — each
    wired to its registry-resolved provider where one applies,
    construction fully lazy so no model loads here. With Phase 18 the
    pipeline is complete: ALL NINE ADR-0008 stages run real workers, and
    the Phase 6 ``NoOpStageWorker`` placeholder is no longer registered
    anywhere.

    ``provider_registry`` defaults to one fresh ``default_provider_registry()``
    call, reused for every ``.get_*()`` below (ADR-0020 bugfix: earlier
    code called ``default_provider_registry()`` once per accessor — four
    times total — each building its own throwaway set of four provider
    instances and keeping only the one accessed; harmless before now
    since construction alone never does I/O, but it meant no caller could
    ever hold the *same* ``ProviderRegistry`` instance the stage workers
    actually use). ``app.application.queue.engine`` now passes in the one
    ``ProviderRegistry`` it also hands to ``ProviderIdleUnloader``, so
    calling ``shutdown()`` through that registry genuinely reaches the
    provider instance a stage worker holds.
    """
    registry = provider_registry or default_provider_registry()
    stage_registry = StageRegistry()
    stage_registry.register(ValidateWorker())
    stage_registry.register(ExtractAudioWorker())
    stage_registry.register(SpeechRecognitionWorker(registry.get_speech()))
    stage_registry.register(SpeakerDetectionWorker(registry.get_diarization()))
    stage_registry.register(TranslationWorker(registry.get_translation()))
    stage_registry.register(TtsWorker(registry.get_tts()))
    stage_registry.register(AudioAlignmentWorker())
    stage_registry.register(RenderingWorker())
    stage_registry.register(ExportWorker())
    return stage_registry
