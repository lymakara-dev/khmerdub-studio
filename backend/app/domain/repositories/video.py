"""Video repository interface."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID

from backend.app.domain.entities.video import Asset, Video


class VideoRepository(ABC):
    """Persistence boundary for the video aggregate (videos and assets)."""

    @abstractmethod
    def save(self, video: Video) -> Video:
        """Insert or update a video and return the persisted state."""

    @abstractmethod
    def get(self, video_id: UUID) -> Video | None:
        """Return the video with the given identifier, if present."""

    @abstractmethod
    def list_for_project(self, project_id: UUID) -> list[Video]:
        """Return a project's videos ordered by creation time."""

    @abstractmethod
    def add_many(self, videos: Sequence[Video]) -> list[Video]:
        """Insert a batch of videos in one flush (bulk import)."""

    @abstractmethod
    def delete(self, video_id: UUID) -> None:
        """Delete a video and all dependent rows in dependency order.

        The operation is a no-op when the video does not exist.
        """

    @abstractmethod
    def save_asset(self, asset: Asset) -> Asset:
        """Insert or update a generated asset and return the persisted state."""

    @abstractmethod
    def list_assets(self, video_id: UUID) -> list[Asset]:
        """Return a video's generated assets ordered by creation time."""

    @abstractmethod
    def delete_subtitle_assets_for_video(self, video_id: UUID) -> None:
        """Bulk-delete every ``subtitle`` asset row belonging to a video.

        The narrow delete backing the ``ExportWorker``'s replacement
        persistence (ADR-0018; the same posture as Phase 13's
        ``delete_tts_outputs_for_transcript`` and Phase 16's
        ``delete_render_jobs_for_job``): only the video's subtitle asset
        rows are removed — never other asset types, the video, or its
        files. A no-op when the video has no subtitle assets.
        """
