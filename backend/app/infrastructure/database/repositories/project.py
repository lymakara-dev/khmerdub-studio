"""SQLite implementation of the project repository."""

from uuid import UUID

from sqlalchemy import select

from backend.app.domain.entities.project import Project
from backend.app.domain.repositories.project import ProjectRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository
from backend.app.infrastructure.database.repositories.deletion import (
    delete_project_subtree,
)


def _to_domain(model: models.Project) -> Project:
    """Map a project row to its domain entity."""
    return Project(
        name=model.name,
        root_path=model.root_path,
        description=model.description,
        thumbnail_path=model.thumbnail_path,
        last_opened_at=model.last_opened_at,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqliteProjectRepository(SqliteRepository, ProjectRepository):
    """SQLite-backed persistence for the project aggregate."""

    def save(self, project: Project) -> Project:
        """Insert or update a project and return the persisted state."""
        model = self._session.get(models.Project, project.id)
        if model is None:
            model = models.Project(id=project.id)
            self._session.add(model)
        model.name = project.name
        model.root_path = project.root_path
        model.description = project.description
        model.thumbnail_path = project.thumbnail_path
        model.last_opened_at = project.last_opened_at
        self._session.flush()
        return _to_domain(model)

    def get(self, project_id: UUID) -> Project | None:
        """Return the project with the given identifier, if present."""
        model = self._session.get(models.Project, project_id)
        return None if model is None else _to_domain(model)

    def list_all(self) -> list[Project]:
        """Return every project ordered by creation time."""
        statement = select(models.Project).order_by(
            models.Project.created_at, models.Project.id
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def list_recent(self) -> list[Project]:
        """Return every project ordered by recency (ADR-0007)."""
        statement = select(models.Project).order_by(
            models.Project.last_opened_at.desc().nulls_last(),
            models.Project.updated_at.desc(),
            models.Project.id,
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def delete(self, project_id: UUID) -> None:
        """Delete a project and all dependent rows in dependency order."""
        delete_project_subtree(self._session, project_id)
        self._session.flush()
