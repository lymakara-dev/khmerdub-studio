"""Cache repository interface."""

from abc import ABC, abstractmethod

from backend.app.domain.entities.cache import CacheEntry


class CacheRepository(ABC):
    """Persistence boundary for reusable AI results keyed by cache key."""

    @abstractmethod
    def save(self, entry: CacheEntry) -> CacheEntry:
        """Create or overwrite the entry for its cache key (upsert)."""

    @abstractmethod
    def get_by_key(self, cache_key: str) -> CacheEntry | None:
        """Return the entry stored under a cache key, if present."""

    @abstractmethod
    def delete(self, cache_key: str) -> None:
        """Delete the entry stored under a cache key.

        The operation is a no-op when the entry does not exist.
        """
