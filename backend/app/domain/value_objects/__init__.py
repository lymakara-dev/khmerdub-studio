"""Value objects: pure vocabularies layered on top of untyped columns.

Part 19 deliberately left ``jobs.status``, ``jobs.stage``, and
``jobs.priority`` without canonical values; ADR-0008 supplies them here.
The columns themselves remain plain string/integer types (ADR-0008,
Consequences) — these enums are the enforcement layer.
"""

from backend.app.domain.value_objects.job_status import (
    TERMINAL_STATUSES,
    JobStatus,
)
from backend.app.domain.value_objects.priority import Priority
from backend.app.domain.value_objects.stage import (
    RENDER_STAGES,
    STAGE_ORDER,
    PipelineKind,
    Stage,
    next_stage,
    pipeline_kind_for_stage,
)

__all__ = [
    "RENDER_STAGES",
    "STAGE_ORDER",
    "TERMINAL_STATUSES",
    "JobStatus",
    "PipelineKind",
    "Priority",
    "Stage",
    "next_stage",
    "pipeline_kind_for_stage",
]
