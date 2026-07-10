"""Project read use cases.

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the project repository inside it, so route handlers never
touch repositories or sessions (part 05, Application Layer).
"""

import base64
import logging
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError
from backend.app.domain.entities.project import Project
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)

#: ADR-0010's thumbnail generator always writes a JPEG (``thumbnail.jpg``),
#: so a path whose type cannot be guessed still gets a truthful default.
_DEFAULT_THUMBNAIL_MIME = "image/jpeg"


def get_project(project_id: UUID) -> Project:
    """Return the stored project with the supplied identifier."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).get(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    return project


def list_projects() -> list[Project]:
    """Return every project ordered by recency (ADR-0007).

    Most recently opened projects come first; never-opened projects
    follow, most recently updated first, with the identifier as the
    deterministic tie-break. The list is unpaginated: part 20 defines no
    pagination conventions and the desktop app reads a local database.
    """
    with session_scope() as session:
        return SqliteProjectRepository(session).list_recent()


@dataclass(frozen=True, slots=True)
class ProjectThumbnail:
    """A project's thumbnail content, ready for the API envelope (ADR-0017).

    Both fields are ``None`` when the project has no thumbnail yet or its
    stored path is unreadable on disk — success with null content, never
    an error (ADR-0010's harmless-leak posture).
    """

    content_base64: str | None
    mime_type: str | None


def get_project_thumbnail(project_id: UUID) -> ProjectThumbnail:
    """Return the project's thumbnail bytes base64-encoded (ADR-0017).

    Backs ``GET /projects/{id}/thumbnail`` using ADR-0010's base64 asset
    convention. Raises :class:`ProjectNotFoundError` for an unknown
    project. A project without a thumbnail — most projects start that way
    — or whose stored path no longer resolves to a readable file (the
    source video's media directory removed outside ``delete_video``)
    yields null content, with a logged warning in the unreadable case.
    """
    with session_scope() as session:
        project = SqliteProjectRepository(session).get(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    if project.thumbnail_path is None:
        return ProjectThumbnail(content_base64=None, mime_type=None)

    try:
        raw_bytes = Path(project.thumbnail_path).read_bytes()
    except OSError as exc:
        LOGGER.warning(
            "Project thumbnail unreadable for project %s: %s", project_id, exc
        )
        return ProjectThumbnail(content_base64=None, mime_type=None)

    guessed_mime, _ = mimetypes.guess_type(project.thumbnail_path)
    return ProjectThumbnail(
        content_base64=base64.b64encode(raw_bytes).decode("ascii"),
        mime_type=guessed_mime or _DEFAULT_THUMBNAIL_MIME,
    )
