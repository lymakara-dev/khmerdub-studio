"""Cache-entry domain entity."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """A reusable AI result keyed for lookup (part 19, cache_entries)."""

    cache_key: str
    cache_type: str
    provider: str | None = None
    checksum: str | None = None
    payload: str | None = None
    expires_at: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime | None = None
    updated_at: datetime | None = None
