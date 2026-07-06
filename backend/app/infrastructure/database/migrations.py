"""Alembic migration execution."""

import logging
import os
import subprocess
import sys
from pathlib import Path

from backend.app.infrastructure.database.backup import create_pre_migration_backup

LOGGER = logging.getLogger(__name__)


def run_database_migrations(database_url: str) -> None:
    """Upgrade the configured database to the latest schema revision.

    An automatic backup of the existing SQLite database is taken first
    (part 19, Backup); a failed backup aborts the migration.
    """
    create_pre_migration_backup(database_url)
    backend_directory = Path(__file__).resolve().parents[3]
    environment = os.environ.copy()
    environment["KHMERDUB_DATABASE_URL"] = database_url
    LOGGER.info("Starting database migrations")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(backend_directory / "alembic.ini"),
            "upgrade",
            "head",
        ],
        cwd=backend_directory.parent,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        LOGGER.error("Database migration failed: %s", result.stderr.strip())
        raise RuntimeError("Database migration failed")
    LOGGER.info("Database migrations completed")
