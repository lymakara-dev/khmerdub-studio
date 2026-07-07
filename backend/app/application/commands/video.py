"""Video write use cases: ``ImportVideo`` and delete (part 05, ADR-0009).

``import_videos`` owns the unit of work for a whole batch: it validates,
probes, checksums, and deduplicates every path against both the
project's existing videos and the rest of the batch, then persists
everything that survives in one atomic ``add_many`` call. A bad path
never blocks the rest of the batch (ADR-0009, partial success).
"""

import logging
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

from backend.app.application.commands.queue import create_job
from backend.app.application.errors import ProjectNotFoundError, VideoNotFoundError
from backend.app.config.settings import get_settings
from backend.app.domain.entities.video import Asset, Video
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.probe import MediaProbeError, probe_media
from backend.app.infrastructure.ffmpeg.thumbnail import (
    ThumbnailExtractionError,
    extract_thumbnail,
    select_thumbnail_timestamp_ms,
)
from backend.app.infrastructure.filesystem.checksum import compute_sha256
from backend.app.infrastructure.filesystem.path_validation import (
    PathValidationError,
    validate_media_path,
)

LOGGER = logging.getLogger(__name__)

ImportSkipCode = Literal["INVALID_MEDIA", "DUPLICATE_VIDEO"]

_DUPLICATE_MESSAGE = "A video with identical content already exists in this project"


@dataclass(frozen=True, slots=True)
class ImportSkip:
    """One rejected path from an import batch (ADR-0009 response shape)."""

    path: str
    code: ImportSkipCode
    message: str


@dataclass(frozen=True, slots=True)
class ImportResult:
    """Per-path outcome of an ``ImportVideo`` batch call (ADR-0009)."""

    imported: list[Video]
    skipped: list[ImportSkip]


def import_videos(project_id: UUID, paths: Sequence[str]) -> ImportResult:
    """Validate, probe, checksum, and persist a batch of import paths.

    Duplicate detection runs against the project's existing videos and
    the rest of the batch; the database's
    ``uq_videos_project_id_checksum`` constraint is only a backstop
    (ADR-0009). Raises :class:`ProjectNotFoundError` if ``project_id``
    does not reference an existing project, before any path is touched.
    """
    with session_scope() as session:
        project_exists = SqliteProjectRepository(session).get(project_id) is not None
    if not project_exists:
        raise ProjectNotFoundError(project_id)

    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        seen_checksums = {
            video.checksum for video in repository.list_for_project(project_id)
        }

        to_persist: list[Video] = []
        skipped: list[ImportSkip] = []

        for raw_path in paths:
            try:
                resolved = validate_media_path(raw_path)
                media = probe_media(resolved)
                checksum = compute_sha256(resolved)
            except (PathValidationError, MediaProbeError) as exc:
                skipped.append(
                    ImportSkip(path=raw_path, code="INVALID_MEDIA", message=exc.reason)
                )
                continue
            except OSError:
                skipped.append(
                    ImportSkip(
                        path=raw_path,
                        code="INVALID_MEDIA",
                        message="path could not be read",
                    )
                )
                continue

            if checksum in seen_checksums:
                skipped.append(
                    ImportSkip(
                        path=raw_path,
                        code="DUPLICATE_VIDEO",
                        message=_DUPLICATE_MESSAGE,
                    )
                )
                continue

            seen_checksums.add(checksum)
            to_persist.append(
                Video(
                    project_id=project_id,
                    filename=resolved.name,
                    source_path=str(resolved),
                    width=media.width,
                    height=media.height,
                    fps=media.fps,
                    duration_ms=media.duration_ms,
                    video_codec=media.video_codec,
                    audio_codec=media.audio_codec,
                    checksum=checksum,
                )
            )

        imported = repository.add_many(to_persist) if to_persist else []

    for video in imported:
        _generate_thumbnail(video)
        _create_job_for_video(video.id)

    LOGGER.info(
        "Video import batch complete: requested=%d imported=%d skipped=%d",
        len(paths),
        len(imported),
        len(skipped),
    )
    return ImportResult(imported=imported, skipped=skipped)


def _media_directory(video_id: UUID) -> Path:
    """Return ``<data_directory>/media/<video_id>``, created on demand."""
    media_dir = get_settings().data_directory / "media" / str(video_id)
    media_dir.mkdir(parents=True, exist_ok=True)
    return media_dir


def _generate_thumbnail(video: Video) -> None:
    """Generate and persist a video's thumbnail asset (ADR-0010).

    Runs synchronously inside the import call (part 09, alongside the
    FFprobe validation this command already performs) so the video shows
    a real thumbnail the moment it is imported. A generation failure is
    logged and does not fail the import batch — a corrupt-enough file to
    fail thumbnail extraction after already passing FFprobe validation is
    an edge case worth not blocking import over.
    """
    try:
        media_dir = _media_directory(video.id)
        thumbnail_path = media_dir / "thumbnail.jpg"
        timestamp_ms = select_thumbnail_timestamp_ms(video.duration_ms)
        extract_thumbnail(
            Path(video.source_path), thumbnail_path, timestamp_ms=timestamp_ms
        )
        with session_scope() as session:
            SqliteVideoRepository(session).save_asset(
                Asset(
                    video_id=video.id,
                    asset_type="thumbnail",
                    file_path=str(thumbnail_path),
                )
            )
    except (ThumbnailExtractionError, OSError) as exc:
        LOGGER.warning(
            "Thumbnail generation failed for video %s: %s", video.id, exc
        )


def _create_job_for_video(video_id: UUID) -> None:
    """Create the video's pipeline job, created but not started (ADR-0010).

    A failure here is logged and does not fail the import batch — the
    video row already committed is a strictly better outcome than losing
    it over a job-row insert failure.
    """
    try:
        create_job(video_id)
    except Exception:  # noqa: BLE001 - any failure here must not fail import
        LOGGER.exception("Job creation failed for video %s", video_id)


def delete_video(video_id: UUID) -> None:
    """Delete a video and its dependent rows atomically.

    Best-effort removes the video's ``media/<video_id>/`` directory of
    generated assets after the DB transaction commits (ADR-0010): the DB
    rows are the source of truth, so a filesystem failure here is logged,
    not raised — a stray directory is a harmless leak, not a correctness
    problem.
    """
    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        found = repository.get(video_id) is not None
        if found:
            repository.delete(video_id)
    if not found:
        raise VideoNotFoundError(video_id)

    media_dir = get_settings().data_directory / "media" / str(video_id)
    try:
        shutil.rmtree(media_dir, ignore_errors=False)
    except FileNotFoundError:
        pass
    except OSError as exc:
        LOGGER.warning(
            "Failed to remove media directory for video %s: %s", video_id, exc
        )
    LOGGER.info("Video deleted: %s", video_id)
