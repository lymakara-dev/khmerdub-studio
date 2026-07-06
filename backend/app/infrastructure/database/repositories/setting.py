"""SQLite implementation of the settings repository."""

from uuid import UUID

from sqlalchemy import ColumnElement, delete, select

from backend.app.domain.entities.setting import Setting
from backend.app.domain.repositories.setting import SettingsRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository


def _to_domain(model: models.Setting) -> Setting:
    """Map a setting row to its domain entity."""
    return Setting(
        key=model.key,
        value=model.value,
        value_type=model.value_type,
        project_id=model.project_id,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _scope_filter(project_id: UUID | None) -> ColumnElement[bool]:
    """Build the scope predicate: NULL project means global scope."""
    if project_id is None:
        return models.Setting.project_id.is_(None)
    return models.Setting.project_id == project_id


class SqliteSettingsRepository(SqliteRepository, SettingsRepository):
    """SQLite-backed persistence for scoped configuration values."""

    def set(
        self,
        key: str,
        value: str,
        value_type: str,
        project_id: UUID | None = None,
    ) -> Setting:
        """Create or overwrite the setting for a key within a scope.

        Upsert semantics guarantee a scope never stores duplicate keys
        (WP-1 lead ruling: key uniqueness is not schema-enforced).
        """
        statement = select(models.Setting).where(
            models.Setting.key == key, _scope_filter(project_id)
        )
        model = self._session.scalars(statement).one_or_none()
        if model is None:
            model = models.Setting(key=key, project_id=project_id)
            self._session.add(model)
        model.value = value
        model.value_type = value_type
        self._session.flush()
        return _to_domain(model)

    def get(self, key: str, project_id: UUID | None = None) -> Setting | None:
        """Return the setting for a key within a scope, if present."""
        statement = select(models.Setting).where(
            models.Setting.key == key, _scope_filter(project_id)
        )
        model = self._session.scalars(statement).one_or_none()
        return None if model is None else _to_domain(model)

    def list_for_scope(self, project_id: UUID | None = None) -> list[Setting]:
        """Return every setting within a scope ordered by key."""
        statement = (
            select(models.Setting)
            .where(_scope_filter(project_id))
            .order_by(models.Setting.key)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def delete(self, key: str, project_id: UUID | None = None) -> None:
        """Delete the setting for a key within a scope."""
        self._session.execute(
            delete(models.Setting).where(
                models.Setting.key == key, _scope_filter(project_id)
            )
        )
        self._session.flush()
