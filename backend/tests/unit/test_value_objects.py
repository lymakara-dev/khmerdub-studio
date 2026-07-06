"""ADR-0008 value object tests: priority encoding and stage ordering."""

from backend.app.domain.value_objects.priority import Priority
from backend.app.domain.value_objects.stage import (
    STAGE_ORDER,
    PipelineKind,
    Stage,
    next_stage,
    pipeline_kind_for_stage,
)


def test_priority_levels_match_adr_0008_integers() -> None:
    """Priority levels are spaced exactly as ADR-0008 records them."""
    assert Priority.LOW == 0
    assert Priority.NORMAL == 10
    assert Priority.HIGH == 20
    assert Priority.CRITICAL == 30
    assert Priority.default() is Priority.NORMAL


def test_stage_order_matches_part_10_nine_stages() -> None:
    """The nine-stage pipeline order matches ADR-0008 exactly."""
    assert STAGE_ORDER == (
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


def test_next_stage_walks_the_order_and_ends_at_export() -> None:
    """Each stage advances to the next; export is the terminal stage."""
    for current, expected in zip(STAGE_ORDER, STAGE_ORDER[1:], strict=False):
        assert next_stage(current) == expected
    assert next_stage(Stage.EXPORT) is None


def test_rendering_and_export_are_the_render_pipeline() -> None:
    """Only rendering/export belong to the render pipeline; the rest are AI."""
    render_stages = {
        stage
        for stage in STAGE_ORDER
        if pipeline_kind_for_stage(stage) is PipelineKind.RENDER
    }
    assert render_stages == {Stage.RENDERING, Stage.EXPORT}
    ai_stages = set(STAGE_ORDER) - render_stages
    assert all(pipeline_kind_for_stage(stage) is PipelineKind.AI for stage in ai_stages)
