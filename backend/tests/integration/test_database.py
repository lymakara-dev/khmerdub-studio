"""SQLite and Alembic integration tests."""

import sqlite3
from pathlib import Path

from backend.app.config import Settings
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
)


def test_database_initialization_applies_migration(tmp_path: Path) -> None:
    """Initialization creates SQLite with required pragmas and revision."""
    database_path = tmp_path / "application.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")

    initialize_database(settings)
    dispose_database()

    with sqlite3.connect(database_path) as connection:
        revision = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()

    assert revision == ("20260703_0001",)
    # Foreign keys are enabled per SQLAlchemy connection, not globally in SQLite.
    assert foreign_keys == (0,)
    assert journal_mode == ("wal",)
