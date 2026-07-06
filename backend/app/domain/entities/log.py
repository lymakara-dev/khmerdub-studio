"""Structured log domain entity."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class LogEntry:
    """A structured application event record (part 19, logs)."""

    severity: str
    category: str
    source: str
    message: str
    context_json: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
