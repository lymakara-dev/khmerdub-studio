"""SQLAlchemy engine and session lifecycle."""

import logging
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import Settings

LOGGER = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _enable_sqlite_pragmas(engine: Engine) -> None:
    """Enable required SQLite integrity and concurrency settings."""

    @event.listens_for(engine, "connect")
    def set_sqlite_pragmas(dbapi_connection: object, _: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
        finally:
            cursor.close()


def create_database_engine(settings: Settings) -> Engine:
    """Create a configured SQLAlchemy engine."""
    if settings.database_url is None:
        raise ValueError("A database URL is required")

    url = make_url(settings.database_url)
    if url.get_backend_name() == "sqlite" and url.database not in (None, ":memory:"):
        database_path = url.database
        if database_path is not None:
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    if url.get_backend_name() == "sqlite":
        _enable_sqlite_pragmas(engine)
    return engine


def initialize_database(settings: Settings) -> None:
    """Initialize the engine, session factory, and database schema."""
    global _engine, _session_factory

    engine = create_database_engine(settings)
    from backend.app.infrastructure.database.migrations import (
        run_database_migrations,
    )

    if settings.database_url is None:
        raise ValueError("A database URL is required")
    run_database_migrations(settings.database_url)
    with engine.connect():
        pass
    _engine = engine
    _session_factory = sessionmaker(bind=engine, expire_on_commit=False)


def dispose_database() -> None:
    """Release database resources held by the process."""
    global _engine, _session_factory

    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_database_session() -> Generator[Session]:
    """Provide a transactional SQLAlchemy session to an API request."""
    if _session_factory is None:
        raise RuntimeError("Database has not been initialized")

    session = _session_factory()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Generator[Session]:
    """Provide a unit-of-work session with atomic commit semantics.

    The session commits once the block completes and rolls back on any
    failure, so multi-write operations (queue updates, checkpoint
    writes, bulk imports) apply atomically (parts 11/19, Transactions).
    """
    if _session_factory is None:
        raise RuntimeError("Database has not been initialized")

    session = _session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        LOGGER.exception("Unit of work failed; rolling back transaction")
        session.rollback()
        raise
    finally:
        session.close()
