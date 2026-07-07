"""Video write use cases: ``ImportVideo`` and delete (part 05, ADR-0009).

``import_videos`` owns the unit of work for a whole batch: it validates,
probes, checksums, and deduplicates every path against both the
project's existing videos and the rest of the batch, then persists
everything that survives in one atomic ``add_many`` call. A bad path
never blocks the rest of the batch (ADR-0009, partial success).
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError, VideoNotFoundError
from backend.app.domain.entities.video import Video
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.probe import MediaProbeError, probe_media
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

    LOGGER.info(
        "Video import batch complete: requested=%d imported=%d skipped=%d",
        len(paths),
        len(imported),
        len(skipped),
    )
    return ImportResult(imported=imported, skipped=skipped)


def delete_video(video_id: UUID) -> None:
    """Delete a video and its dependent rows atomically."""
    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        found = repository.get(video_id) is not None
        if found:
            repository.delete(video_id)
    if not found:
        raise VideoNotFoundError(video_id)
    LOGGER.info("Video deleted: %s", video_id)
