"""Video read use cases (part 05, ADR-0009 list endpoint; ADR-0010 assets)."""

import base64
import logging
from dataclasses import dataclass
from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError, VideoNotFoundError
from backend.app.domain.entities.video import Video
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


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


def get_linked_job_id(video_id: UUID) -> UUID | None:
    """Return the id of the video's linked job, if any (ADR-0010).

    In practice a video has exactly one job (Phase 8's ``create_job`` call
    at import time; retry reuses the existing row rather than creating a
    second one). If more than one somehow exists, the most recently
    created one is used — ``list_for_video`` orders by creation time, so
    that is simply the last entry.
    """
    with session_scope() as session:
        jobs = SqliteJobRepository(session).list_for_video(video_id)
    return jobs[-1].id if jobs else None


@dataclass(frozen=True, slots=True)
class AssetContent:
    """One generated asset's content, ready for the API envelope (ADR-0010)."""

    id: UUID
    asset_type: str
    content_base64: str


def list_asset_content(video_id: UUID) -> list[AssetContent]:
    """Return a video's generated assets with their raw bytes base64-encoded.

    Backs ``GET /videos/{id}/assets`` (ADR-0010): every asset type,
    including the waveform's JSON file, is delivered as the same
    ``content_base64`` field with no per-type branching. Raises
    :class:`VideoNotFoundError` if ``video_id`` does not reference an
    existing video. An asset whose file is missing on disk (the DB row
    outliving the file is not expected in normal operation, but is not
    fatal) is skipped from the response with a logged warning rather than
    failing the whole request.
    """
    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        video_exists = repository.get(video_id) is not None
        assets = repository.list_assets(video_id) if video_exists else []
    if not video_exists:
        raise VideoNotFoundError(video_id)

    contents: list[AssetContent] = []
    for asset in assets:
        try:
            with open(asset.file_path, "rb") as asset_file:
                raw_bytes = asset_file.read()
        except OSError as exc:
            LOGGER.warning(
                "Asset file missing for video %s (asset %s, type=%s): %s",
                video_id,
                asset.id,
                asset.asset_type,
                exc,
            )
            continue
        contents.append(
            AssetContent(
                id=asset.id,
                asset_type=asset.asset_type,
                content_base64=base64.b64encode(raw_bytes).decode("ascii"),
            )
        )
    return contents
