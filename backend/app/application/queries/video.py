"""Video read use cases (part 05, ADR-0009 list endpoint)."""

from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError, VideoNotFoundError
from backend.app.domain.entities.video import Video
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope


def get_video(video_id: UUID) -> Video:
    """Return the stored video with the supplied identifier."""
    with session_scope() as session:
        video = SqliteVideoRepository(session).get(video_id)
    if video is None:
        raise VideoNotFoundError(video_id)
    return video


def list_videos(project_id: UUID) -> list[Video]:
    """Return a project's videos ordered by creation time.

    Backs ``GET /videos?project_id=`` (ADR-0009). Raises
    :class:`ProjectNotFoundError` if ``project_id`` does not reference an
    existing project.
    """
    with session_scope() as session:
        project_exists = SqliteProjectRepository(session).get(project_id) is not None
        videos = (
            SqliteVideoRepository(session).list_for_project(project_id)
            if project_exists
            else []
        )
    if not project_exists:
        raise ProjectNotFoundError(project_id)
    return videos
