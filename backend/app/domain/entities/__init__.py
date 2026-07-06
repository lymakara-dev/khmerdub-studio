"""Domain entities: thin data carriers mirroring the part 19 schema."""

from backend.app.domain.entities.cache import CacheEntry
from backend.app.domain.entities.job import Job, RenderJob, StageCheckpoint
from backend.app.domain.entities.log import LogEntry
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.setting import Setting
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import (
    Translation,
    TtsOutput,
    VoiceAssignment,
)
from backend.app.domain.entities.video import Asset, Video

__all__ = [
    "Asset",
    "CacheEntry",
    "Job",
    "LogEntry",
    "Project",
    "RenderJob",
    "Setting",
    "Speaker",
    "StageCheckpoint",
    "Transcript",
    "TranscriptSegment",
    "Translation",
    "TtsOutput",
    "Video",
    "VoiceAssignment",
]
