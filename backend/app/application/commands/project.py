"""Project write use cases.

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the project repository inside it, so route handlers never
touch repositories or sessions (part 05, Application Layer).
"""

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

from backend.app.application.errors import ProjectNotFoundError
from backend.app.domain.entities.project import Project
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


def create_project(
    name: str, root_path: str, description: str | None = None
) -> Project:
    """Create and persist a new project."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name=name, root_path=root_path, description=description)
        )
    LOGGER.info("Project created: %s", project.id)
    return project


@dataclass(frozen=True, slots=True)
class ProjectUpdates:
    """Requested field changes for an existing project.

    ``mark_opened`` is the ADR-0007 recency trigger: when set, the server
    stamps ``last_opened_at`` with the current UTC time. Clients never
    supply the timestamp themselves. ``clear_description`` distinguishes
    "set the description to null" from "leave it untouched".
    """

    name: str | None = None
    description: str | None = None
    clear_description: bool = False
    mark_opened: bool = False


def _apply_updates(project: Project, updates: ProjectUpdates) -> Project:
    """Return a copy of the project with the requested changes applied."""
    if updates.clear_description:
        description = None
    elif updates.description is not None:
        description = updates.description
    else:
        description = project.description
    return replace(
        project,
        name=updates.name if updates.name is not None else project.name,
        description=description,
        last_opened_at=(
            datetime.now(UTC) if updates.mark_opened else project.last_opened_at
        ),
    )


def update_project(project_id: UUID, updates: ProjectUpdates) -> Project:
    """Apply field updates and the recency trigger to a stored project."""
    with session_scope() as session:
        repository = SqliteProjectRepository(session)
        existing = repository.get(project_id)
        updated = (
            None
            if existing is None
            else repository.save(_apply_updates(existing, updates))
        )
    if updated is None:
        raise ProjectNotFoundError(project_id)
    LOGGER.info(
        "Project updated: %s (opened=%s)", updated.id, updates.mark_opened
    )
    return updated


def delete_project(project_id: UUID) -> None:
    """Delete a project and its entire dependent subtree atomically."""
    with session_scope() as session:
        repository = SqliteProjectRepository(session)
        found = repository.get(project_id) is not None
        if found:
            repository.delete(project_id)
    if not found:
        raise ProjectNotFoundError(project_id)
    LOGGER.info("Project deleted: %s", project_id)
