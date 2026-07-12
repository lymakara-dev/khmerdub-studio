"""Cache repository interface.

``CacheEntry.payload`` (ADR-0020 WP-2) is the actual reusable result
(e.g. a translated/refined phrase) stored under the entry's cache key;
``save``/``get_by_key`` already move the whole entity, so the payload
travels through them with no new abstract methods needed. This
repository is deliberately dumb persistence only: cache-key derivation,
TTL policy, and expiry interpretation are the caller's business logic
(ADR-0020 WP-2 wires them into ``TranslationWorker``), not this
boundary's.
"""

from abc import ABC, abstractmethod

from backend.app.domain.entities.cache import CacheEntry


class CacheRepository(ABC):
    """Persistence boundary for reusable AI results keyed by cache key."""

    @abstractmethod
    def save(self, entry: CacheEntry) -> CacheEntry:
        """Create or overwrite the entry, including its payload, for its
        cache key (upsert)."""

    @abstractmethod
    def get_by_key(self, cache_key: str) -> CacheEntry | None:
        """Return the entry, including its payload, stored under a cache key.

        Returns the raw stored entry regardless of ``expires_at`` — this
        repository does not interpret expiry, the caller does.
        """

    @abstractmethod
    def delete(self, cache_key: str) -> None:
        """Delete the entry stored under a cache key.

        The operation is a no-op when the entry does not exist.
        """
