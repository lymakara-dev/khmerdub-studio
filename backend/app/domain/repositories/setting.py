"""Settings repository interface."""

from abc import ABC, abstractmethod
from uuid import UUID

from backend.app.domain.entities.setting import Setting


class SettingsRepository(ABC):
    """Persistence boundary for scoped configuration values.

    ``project_id`` selects the scope: ``None`` addresses the global scope
    and a project identifier addresses that project's scope. Writes are
    upserts so duplicate keys can never exist within one scope (WP-1
    lead ruling: key uniqueness is not schema-enforced).
    """

    @abstractmethod
    def set(
        self,
        key: str,
        value: str,
        value_type: str,
        project_id: UUID | None = None,
    ) -> Setting:
        """Create or overwrite the setting for a key within a scope."""

    @abstractmethod
    def get(self, key: str, project_id: UUID | None = None) -> Setting | None:
        """Return the setting for a key within a scope, if present."""

    @abstractmethod
    def list_for_scope(self, project_id: UUID | None = None) -> list[Setting]:
        """Return every setting within a scope ordered by key."""

    @abstractmethod
    def delete(self, key: str, project_id: UUID | None = None) -> None:
        """Delete the setting for a key within a scope.

        The operation is a no-op when the setting does not exist.
        """
