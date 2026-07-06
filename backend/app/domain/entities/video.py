"""Video and generated-asset domain entities."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Video:
    """An imported source video with its probed media metadata."""

    project_id: UUID
    filename: str
    source_path: str
    width: int
    height: int
    fps: float
    duration_ms: int
    video_codec: str
    checksum: str
    audio_codec: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Asset:
    """A generated file tracked for a video (part 19, assets)."""

    video_id: UUID
    asset_type: str
    file_path: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
