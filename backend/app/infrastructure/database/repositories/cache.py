"""SQLite implementation of the cache repository."""

from sqlalchemy import delete, select

from backend.app.domain.entities.cache import CacheEntry
from backend.app.domain.repositories.cache import CacheRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository


def _to_domain(model: models.CacheEntry) -> CacheEntry:
    """Map a cache-entry row to its domain entity."""
    return CacheEntry(
        cache_key=model.cache_key,
        cache_type=model.cache_type,
        provider=model.provider,
        checksum=model.checksum,
        payload=model.payload,
        expires_at=model.expires_at,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqliteCacheRepository(SqliteRepository, CacheRepository):
    """SQLite-backed persistence for reusable AI results."""

    def save(self, entry: CacheEntry) -> CacheEntry:
        """Create or overwrite the entry for its cache key (upsert)."""
        statement = select(models.CacheEntry).where(
            models.CacheEntry.cache_key == entry.cache_key
        )
        model = self._session.scalars(statement).one_or_none()
        if model is None:
            model = models.CacheEntry(id=entry.id, cache_key=entry.cache_key)
            self._session.add(model)
        model.cache_type = entry.cache_type
        model.provider = entry.provider
        model.checksum = entry.checksum
        model.payload = entry.payload
        model.expires_at = entry.expires_at
        self._session.flush()
        return _to_domain(model)

    def get_by_key(self, cache_key: str) -> CacheEntry | None:
        """Return the entry stored under a cache key, if present."""
        statement = select(models.CacheEntry).where(
            models.CacheEntry.cache_key == cache_key
        )
        model = self._session.scalars(statement).one_or_none()
        return None if model is None else _to_domain(model)

    def delete(self, cache_key: str) -> None:
        """Delete the entry stored under a cache key."""
        self._session.execute(
            delete(models.CacheEntry).where(models.CacheEntry.cache_key == cache_key)
        )
        self._session.flush()
