"""SQLite implementation of the video repository."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select

from backend.app.domain.entities.video import Asset, Video
from backend.app.domain.repositories.video import VideoRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository
from backend.app.infrastructure.database.repositories.deletion import (
    delete_video_subtrees,
)


def _to_domain(model: models.Video) -> Video:
    """Map a video row to its domain entity."""
    return Video(
        project_id=model.project_id,
        filename=model.filename,
        source_path=model.source_path,
        width=model.width,
        height=model.height,
        fps=model.fps,
        duration_ms=model.duration_ms,
        video_codec=model.video_codec,
        checksum=model.checksum,
        audio_codec=model.audio_codec,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _asset_to_domain(model: models.Asset) -> Asset:
    """Map an asset row to its domain entity."""
    return Asset(
        video_id=model.video_id,
        asset_type=model.asset_type,
        file_path=model.file_path,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _apply(model: models.Video, video: Video) -> None:
    """Copy domain fields onto a video row."""
    model.project_id = video.project_id
    model.filename = video.filename
    model.source_path = video.source_path
    model.width = video.width
    model.height = video.height
    model.fps = video.fps
    model.duration_ms = video.duration_ms
    model.video_codec = video.video_codec
    model.audio_codec = video.audio_codec
    model.checksum = video.checksum


class SqliteVideoRepository(SqliteRepository, VideoRepository):
    """SQLite-backed persistence for the video aggregate."""

    def save(self, video: Video) -> Video:
        """Insert or update a video and return the persisted state."""
        model = self._session.get(models.Video, video.id)
        if model is None:
            model = models.Video(id=video.id)
            self._session.add(model)
        _apply(model, video)
        self._session.flush()
        return _to_domain(model)

    def get(self, video_id: UUID) -> Video | None:
        """Return the video with the given identifier, if present."""
        model = self._session.get(models.Video, video_id)
        return None if model is None else _to_domain(model)

    def list_for_project(self, project_id: UUID) -> list[Video]:
        """Return a project's videos ordered by creation time."""
        statement = (
            select(models.Video)
            .where(models.Video.project_id == project_id)
            .order_by(models.Video.created_at, models.Video.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def add_many(self, videos: Sequence[Video]) -> list[Video]:
        """Insert a batch of videos in one flush (bulk import)."""
        rows: list[models.Video] = []
        for video in videos:
            model = models.Video(id=video.id)
            _apply(model, video)
            rows.append(model)
        self._session.add_all(rows)
        self._session.flush()
        return [_to_domain(model) for model in rows]

    def delete(self, video_id: UUID) -> None:
        """Delete a video and all dependent rows in dependency order."""
        video_ids = select(models.Video.id).where(models.Video.id == video_id)
        delete_video_subtrees(self._session, video_ids)
        self._session.flush()

    def save_asset(self, asset: Asset) -> Asset:
        """Insert or update a generated asset and return the persisted state."""
        model = self._session.get(models.Asset, asset.id)
        if model is None:
            model = models.Asset(id=asset.id)
            self._session.add(model)
        model.video_id = asset.video_id
        model.asset_type = asset.asset_type
        model.file_path = asset.file_path
        self._session.flush()
        return _asset_to_domain(model)

    def list_assets(self, video_id: UUID) -> list[Asset]:
        """Return a video's generated assets ordered by creation time."""
        statement = (
            select(models.Asset)
            .where(models.Asset.video_id == video_id)
            .order_by(models.Asset.created_at, models.Asset.id)
        )
        return [_asset_to_domain(model) for model in self._session.scalars(statement)]

    def delete_subtitle_assets_for_video(self, video_id: UUID) -> None:
        """Bulk-delete every ``subtitle`` asset row belonging to a video.

        The narrow delete backing the ``ExportWorker``'s replacement
        persistence (ADR-0018; the same posture as Phase 13's
        ``delete_tts_outputs_for_transcript`` and Phase 16's
        ``delete_render_jobs_for_job``): only the video's subtitle asset
        rows are removed — never other asset types, the video, or its
        files. A no-op when the video has no subtitle assets.
        """
        self._session.execute(
            delete(models.Asset).where(
                models.Asset.video_id == video_id,
                models.Asset.asset_type == "subtitle",
            )
        )
        self._session.flush()
