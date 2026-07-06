"""Job, checkpoint, and render-job domain entities."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Job:
    """A pipeline execution tracked for a video (part 19, jobs)."""

    video_id: UUID
    status: str
    stage: str
    progress: float = 0.0
    priority: int = 0
    retry_count: int = 0
    error_code: str | None = None
    error_message: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class StageCheckpoint:
    """Resumable progress for one pipeline stage of a job."""

    job_id: UUID
    stage: str
    completed: bool = False
    duration_ms: int | None = None
    metadata_json: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class RenderJob:
    """A video export execution tracked for a job (part 19, render_jobs)."""

    job_id: UUID
    encoder: str
    preset: str
    output_path: str
    completed: bool = False
    render_duration_ms: int | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
