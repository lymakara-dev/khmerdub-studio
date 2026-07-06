"""Log repository interface."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from backend.app.domain.entities.log import LogEntry


class LogRepository(ABC):
    """Persistence boundary for structured application event records."""

    @abstractmethod
    def add(self, entry: LogEntry) -> LogEntry:
        """Insert a log entry and return the persisted state."""

    @abstractmethod
    def add_many(self, entries: Sequence[LogEntry]) -> list[LogEntry]:
        """Insert a batch of log entries in one flush (batch insert)."""

    @abstractmethod
    def list_recent(self, limit: int) -> list[LogEntry]:
        """Return the most recent entries, newest first."""
