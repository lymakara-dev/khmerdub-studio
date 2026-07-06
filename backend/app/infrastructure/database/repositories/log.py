"""SQLite implementation of the log repository."""

from collections.abc import Sequence

from sqlalchemy import select

from backend.app.domain.entities.log import LogEntry
from backend.app.domain.repositories.log import LogRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository


def _to_domain(model: models.LogEntry) -> LogEntry:
    """Map a log row to its domain entity."""
    return LogEntry(
        severity=model.severity,
        category=model.category,
        source=model.source,
        message=model.message,
        context_json=model.context_json,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _to_model(entry: LogEntry) -> models.LogEntry:
    """Map a domain log entry to a persistable row."""
    return models.LogEntry(
        id=entry.id,
        severity=entry.severity,
        category=entry.category,
        source=entry.source,
        message=entry.message,
        context_json=entry.context_json,
    )


class SqliteLogRepository(SqliteRepository, LogRepository):
    """SQLite-backed persistence for structured application events."""

    def add(self, entry: LogEntry) -> LogEntry:
        """Insert a log entry and return the persisted state."""
        model = _to_model(entry)
        self._session.add(model)
        self._session.flush()
        return _to_domain(model)

    def add_many(self, entries: Sequence[LogEntry]) -> list[LogEntry]:
        """Insert a batch of log entries in one flush (batch insert)."""
        rows = [_to_model(entry) for entry in entries]
        self._session.add_all(rows)
        self._session.flush()
        return [_to_domain(model) for model in rows]

    def list_recent(self, limit: int) -> list[LogEntry]:
        """Return the most recent entries, newest first."""
        if limit < 1:
            raise ValueError("limit must be a positive integer")
        statement = (
            select(models.LogEntry)
            .order_by(models.LogEntry.created_at.desc(), models.LogEntry.id)
            .limit(limit)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]
