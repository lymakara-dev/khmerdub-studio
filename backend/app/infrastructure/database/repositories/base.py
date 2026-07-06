"""Shared plumbing for SQLite repository implementations."""

from sqlalchemy.orm import Session


class SqliteRepository:
    """Binds a repository to the caller-owned SQLAlchemy session.

    Repositories flush so constraint violations surface at the call
    site, but never commit: the surrounding unit of work
    (``session_scope``) owns the transaction boundary, so multi-write
    operations commit atomically and roll back together on failure.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
