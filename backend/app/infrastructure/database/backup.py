"""Automatic pre-migration SQLite backups (part 19, Backup)."""

import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

LOGGER = logging.getLogger(__name__)

BACKUP_DIRECTORY_NAME = "backups"
_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"


def create_pre_migration_backup(database_url: str) -> Path | None:
    """Back up the SQLite database file before migrations are applied.

    Returns the backup path, or ``None`` when there is nothing to back up:
    a non-SQLite URL (only SQLite is supported today), an in-memory
    database, a database file that does not exist yet, or a file without
    any schema. Raises ``RuntimeError`` when a required backup cannot be
    created, so callers abort the migration instead of running unprotected.
    """
    url = make_url(database_url)
    backend_name = url.get_backend_name()
    if backend_name != "sqlite":
        LOGGER.info(
            "Skipping pre-migration backup: backend '%s' is not SQLite",
            backend_name,
        )
        return None
    if url.database is None or url.database == ":memory:":
        LOGGER.info("Skipping pre-migration backup: in-memory database")
        return None

    database_path = Path(url.database)
    if not database_path.exists():
        LOGGER.info("Skipping pre-migration backup: database file does not exist")
        return None

    backup_path = _build_backup_path(database_path)
    try:
        if not _has_schema(database_path):
            LOGGER.info("Skipping pre-migration backup: database has no schema")
            return None
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        _copy_database(database_path, backup_path)
    except (OSError, sqlite3.Error) as error:
        LOGGER.error("Pre-migration backup failed: %s", error)
        raise RuntimeError("Pre-migration backup failed") from error
    LOGGER.info(
        "Pre-migration backup created: %s/%s",
        BACKUP_DIRECTORY_NAME,
        backup_path.name,
    )
    return backup_path


def _build_backup_path(database_path: Path) -> Path:
    """Return the timestamped backup destination beside the database."""
    timestamp = datetime.now(UTC).strftime(_TIMESTAMP_FORMAT)
    backup_name = f"{database_path.stem}-{timestamp}{database_path.suffix}"
    return database_path.parent / BACKUP_DIRECTORY_NAME / backup_name


def _has_schema(database_path: Path) -> bool:
    """Return True when the database file contains at least one table."""
    with closing(sqlite3.connect(database_path)) as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'"
        ).fetchone()
    return row is not None and int(row[0]) > 0


def _copy_database(database_path: Path, backup_path: Path) -> None:
    """Copy the live database into the backup file via the backup API."""
    with (
        closing(sqlite3.connect(database_path)) as source,
        closing(sqlite3.connect(backup_path)) as destination,
    ):
        source.backup(destination)
