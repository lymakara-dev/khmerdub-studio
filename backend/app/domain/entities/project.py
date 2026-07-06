"""Project domain entity."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Project:
    """A dubbing project grouping imported videos and scoped settings."""

    name: str
    root_path: str
    description: str | None = None
    thumbnail_path: str | None = None
    last_opened_at: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
