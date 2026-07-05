"""Alembic migration integrity tests."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

SCHEMA_TABLES = {
    "projects",
    "videos",
    "jobs",
    "stage_checkpoints",
    "render_jobs",
    "transcripts",
    "transcript_segments",
    "speakers",
    "translations",
    "voice_assignments",
    "tts_outputs",
    "assets",
    "settings",
    "cache_entries",
    "logs",
}


def _run_alembic(database_url: str, *arguments: str) -> None:
    """Run an Alembic command against the supplied database."""
    repository_root = Path(__file__).resolve().parents[3]
    environment = os.environ.copy()
    environment["KHMERDUB_DATABASE_URL"] = database_url
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(repository_root / "backend" / "alembic.ini"),
            *arguments,
        ],
        cwd=repository_root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )


def _table_names(database_path: Path) -> set[str]:
    """Return the user table names present in the SQLite database."""
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    return {name for (name,) in rows}


def _current_revision(database_path: Path) -> str:
    """Return the Alembic revision recorded in the database."""
    with sqlite3.connect(database_path) as connection:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    assert row is not None
    return str(row[0])


def test_migration_upgrade_downgrade_upgrade(tmp_path: Path) -> None:
    """The schema migration is fully reversible and re-appliable."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"

    _run_alembic(database_url, "upgrade", "head")
    assert _table_names(database_path) >= SCHEMA_TABLES
    assert _current_revision(database_path) == "20260706_0002"

    _run_alembic(database_url, "downgrade", "20260703_0001")
    assert _table_names(database_path) & SCHEMA_TABLES == set()
    assert _current_revision(database_path) == "20260703_0001"

    _run_alembic(database_url, "upgrade", "head")
    assert _table_names(database_path) >= SCHEMA_TABLES
    assert _current_revision(database_path) == "20260706_0002"
