"""Project repository interface."""

from abc import ABC, abstractmethod
from uuid import UUID

from backend.app.domain.entities.project import Project


class ProjectRepository(ABC):
    """Persistence boundary for the project aggregate."""

    @abstractmethod
    def save(self, project: Project) -> Project:
        """Insert or update a project and return the persisted state."""

    @abstractmethod
    def get(self, project_id: UUID) -> Project | None:
        """Return the project with the given identifier, if present."""

    @abstractmethod
    def list_all(self) -> list[Project]:
        """Return every project ordered by creation time."""

    @abstractmethod
    def list_recent(self) -> list[Project]:
        """Return every project ordered by recency (ADR-0007).

        Most recently opened projects come first; never-opened projects
        follow, most recently updated first, with the identifier as the
        deterministic tie-break.
        """

    @abstractmethod
    def delete(self, project_id: UUID) -> None:
        """Delete a project and all dependent rows in dependency order.

        The operation is a no-op when the project does not exist.
        """
