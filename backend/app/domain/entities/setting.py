"""Setting domain entity."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class Setting:
    """A typed configuration value with global or project scope.

    Scope is encoded by ``project_id``: ``None`` means global scope and a
    project reference means project scope (part 19, settings).
    """

    key: str
    value: str
    value_type: str
    project_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
