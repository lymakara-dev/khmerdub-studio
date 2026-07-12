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


def _column_names(database_path: Path, table: str) -> set[str]:
    """Return the column names of the supplied table."""
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(row[1]) for row in rows}


def _index_names(database_path: Path, table: str) -> set[str]:
    """Return the index names defined on the supplied table."""
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(f"PRAGMA index_list({table})").fetchall()
    return {str(row[1]) for row in rows}


def _table_sql(database_path: Path, table: str) -> str:
    """Return the ``CREATE TABLE`` statement SQLite stored for ``table``.

    Named ``UNIQUE``/``FOREIGN KEY`` table constraints added via a batch
    (SQLite table-rebuild) migration keep their given name in this SQL
    text, but SQLite's own ``PRAGMA index_list`` renames the resulting
    index to ``sqlite_autoindex_*`` regardless of the constraint's
    declared name — so the constraint's name is only observable here.
    """
    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
    assert row is not None
    return str(row[0])


def test_migration_upgrade_downgrade_upgrade(tmp_path: Path) -> None:
    """The schema migrations are fully reversible and re-appliable."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"

    _run_alembic(database_url, "upgrade", "head")
    assert _table_names(database_path) >= SCHEMA_TABLES
    assert _current_revision(database_path) == "20260712_0005"

    _run_alembic(database_url, "downgrade", "20260703_0001")
    assert _table_names(database_path) & SCHEMA_TABLES == set()
    assert _current_revision(database_path) == "20260703_0001"

    _run_alembic(database_url, "upgrade", "head")
    assert _table_names(database_path) >= SCHEMA_TABLES
    assert _current_revision(database_path) == "20260712_0005"


def test_recency_migration_is_reversible(tmp_path: Path) -> None:
    """Migration 0003 adds and removes the indexed recency column."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"

    _run_alembic(database_url, "upgrade", "head")
    assert "last_opened_at" in _column_names(database_path, "projects")
    assert "ix_projects_last_opened_at" in _index_names(database_path, "projects")

    _run_alembic(database_url, "downgrade", "20260706_0002")
    assert "last_opened_at" not in _column_names(database_path, "projects")
    assert "ix_projects_last_opened_at" not in _index_names(
        database_path, "projects"
    )
    assert _current_revision(database_path) == "20260706_0002"

    _run_alembic(database_url, "upgrade", "head")
    assert "last_opened_at" in _column_names(database_path, "projects")
    assert _current_revision(database_path) == "20260712_0005"


def test_translation_segment_id_migration_is_reversible(tmp_path: Path) -> None:
    """Migration 0004 adds and removes segment_id plus its constraints (ADR-0013)."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"

    _run_alembic(database_url, "upgrade", "head")
    assert "segment_id" in _column_names(database_path, "translations")
    assert "uq_translations_segment_id" in _table_sql(database_path, "translations")

    _run_alembic(database_url, "downgrade", "20260706_0003")
    assert "segment_id" not in _column_names(database_path, "translations")
    assert "uq_translations_segment_id" not in _table_sql(
        database_path, "translations"
    )
    assert _current_revision(database_path) == "20260706_0003"

    _run_alembic(database_url, "upgrade", "head")
    assert "segment_id" in _column_names(database_path, "translations")
    assert _current_revision(database_path) == "20260712_0005"


def test_cache_entry_payload_migration_is_reversible(tmp_path: Path) -> None:
    """Migration 0005 adds and removes cache_entries.payload (ADR-0020 WP-2)."""
    database_path = tmp_path / "application.sqlite3"
    database_url = f"sqlite:///{database_path}"

    _run_alembic(database_url, "upgrade", "head")
    assert "payload" in _column_names(database_path, "cache_entries")

    _run_alembic(database_url, "downgrade", "20260708_0004")
    assert "payload" not in _column_names(database_path, "cache_entries")
    assert _current_revision(database_path) == "20260708_0004"

    _run_alembic(database_url, "upgrade", "head")
    assert "payload" in _column_names(database_path, "cache_entries")
    assert _current_revision(database_path) == "20260712_0005"
