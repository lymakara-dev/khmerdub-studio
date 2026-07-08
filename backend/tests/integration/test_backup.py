"""Pre-migration backup integration tests."""

import sqlite3
from pathlib import Path

import pytest

from backend.app.infrastructure.database.backup import create_pre_migration_backup
from backend.app.infrastructure.database.migrations import run_database_migrations


def _backup_directory(database_path: Path) -> Path:
    """Return the backup directory expected beside the database file."""
    return database_path.parent / "backups"


def test_backup_skipped_for_missing_database(tmp_path: Path) -> None:
    """No backup is written when the database file does not exist yet."""
    database_path = tmp_path / "application.sqlite3"

    run_database_migrations(f"sqlite:///{database_path}")

    assert not _backup_directory(database_path).exists()


def test_backup_skipped_for_empty_database(tmp_path: Path) -> None:
    """No backup is written when the database file has no schema."""
    database_path = tmp_path / "application.sqlite3"
    database_path.touch()

    run_database_migrations(f"sqlite:///{database_path}")

    assert not _backup_directory(database_path).exists()


def test_backup_created_when_schema_exists(tmp_path: Path) -> None:
    """Migrating an existing database first writes a usable backup."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"
    run_database_migrations(database_url)

    run_database_migrations(database_url)

    backups = sorted(_backup_directory(database_path).iterdir())
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        revision = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()
    assert revision == ("20260708_0004",)


def test_migration_aborts_when_backup_fails(tmp_path: Path) -> None:
    """A failed backup stops the migration before it applies changes."""
    database_path = tmp_path / "application.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE legacy (id INTEGER PRIMARY KEY)")
    # A file where the backup directory belongs makes the backup fail.
    _backup_directory(database_path).write_text("occupied")

    with pytest.raises(RuntimeError, match="Pre-migration backup failed"):
        run_database_migrations(f"sqlite:///{database_path}")

    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    assert {name for (name,) in rows} == {"legacy"}


def test_backup_skipped_for_non_sqlite_url() -> None:
    """Non-SQLite URLs are skipped; only SQLite is supported today."""
    assert create_pre_migration_backup("postgresql://localhost/khmerdub") is None


def test_backup_skipped_for_in_memory_database() -> None:
    """In-memory databases have no file to back up."""
    assert create_pre_migration_backup("sqlite:///:memory:") is None
