"""Project read use cases.

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the project repository inside it, so route handlers never
touch repositories or sessions (part 05, Application Layer).
"""

from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError
from backend.app.domain.entities.project import Project
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
)
from backend.app.infrastructure.database.session import session_scope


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
