"""Domain repository interfaces (part 05, Repository Pattern)."""

from backend.app.domain.repositories.cache import CacheRepository
from backend.app.domain.repositories.job import JobRepository
from backend.app.domain.repositories.log import LogRepository
from backend.app.domain.repositories.project import ProjectRepository
from backend.app.domain.repositories.setting import SettingsRepository
from backend.app.domain.repositories.transcript import TranscriptRepository
from backend.app.domain.repositories.translation import TranslationRepository
from backend.app.domain.repositories.video import VideoRepository

__all__ = [
    "CacheRepository",
    "JobRepository",
    "LogRepository",
    "ProjectRepository",
    "SettingsRepository",
    "TranscriptRepository",
    "TranslationRepository",
    "VideoRepository",
]
