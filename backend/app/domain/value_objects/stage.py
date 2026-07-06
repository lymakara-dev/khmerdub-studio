"""Pipeline stage vocabulary and ordering (ADR-0008, part 10)."""

from enum import StrEnum


class Stage(StrEnum):
    """Canonical stage strings stored in ``jobs.stage`` / ``stage_checkpoints``."""

    VALIDATE = "validate"
    EXTRACT_AUDIO = "extract_audio"
    SPEECH_RECOGNITION = "speech_recognition"
    SPEAKER_DETECTION = "speaker_detection"
    TRANSLATION = "translation"
    TTS = "tts"
    AUDIO_ALIGNMENT = "audio_alignment"
    RENDERING = "rendering"
    EXPORT = "export"


STAGE_ORDER: tuple[Stage, ...] = (
    Stage.VALIDATE,
    Stage.EXTRACT_AUDIO,
    Stage.SPEECH_RECOGNITION,
    Stage.SPEAKER_DETECTION,
    Stage.TRANSLATION,
    Stage.TTS,
    Stage.AUDIO_ALIGNMENT,
    Stage.RENDERING,
    Stage.EXPORT,
)

# The rendering/export stages form the render pipeline; every earlier stage
# is the AI pipeline (part 10, Scheduler: "one AI pipeline; one render
# pipeline when resources permit").
RENDER_STAGES: frozenset[Stage] = frozenset({Stage.RENDERING, Stage.EXPORT})


class PipelineKind(StrEnum):
    """The two concurrency groups the scheduler enforces limits on."""

    AI = "ai"
    RENDER = "render"


def pipeline_kind_for_stage(stage: Stage) -> PipelineKind:
    """Return which concurrency group a stage belongs to."""
    return PipelineKind.RENDER if stage in RENDER_STAGES else PipelineKind.AI


def next_stage(stage: Stage) -> Stage | None:
    """Return the stage that follows the supplied one, or ``None`` at the end."""
    index = STAGE_ORDER.index(stage) + 1
    return STAGE_ORDER[index] if index < len(STAGE_ORDER) else None
