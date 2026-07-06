"""Integrity check and cache cleanup integration tests."""

import sqlite3
from collections.abc import Generator
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine, func, insert, select

from backend.app.config import Settings
from backend.app.infrastructure.database.integrity import (
    check_foreign_keys,
    clean_expired_cache_entries,
    find_orphan_rows,
)
from backend.app.infrastructure.database.migrations import run_database_migrations
from backend.app.infrastructure.database.models import CacheEntry, Project
from backend.app.infrastructure.database.models.mixins import utc_now
from backend.app.infrastructure.database.session import create_database_engine


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    """Return the path of a freshly migrated SQLite database."""
    path = tmp_path / "application.sqlite3"
    run_database_migrations(f"sqlite:///{path}")
    return path


@pytest.fixture
def engine(database_path: Path) -> Generator[Engine]:
    """Provide an engine bound to the migrated test database."""
    settings = Settings(database_url=f"sqlite:///{database_path}")
    database_engine = create_database_engine(settings)
    yield database_engine
    database_engine.dispose()


def _plant_orphan_video(database_path: Path) -> None:
    """Insert a video whose project does not exist (FKs off in sqlite3)."""
    timestamp = "2026-01-01 00:00:00.000000"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO videos (
                id, project_id, filename, source_path, width, height, fps,
                duration_ms, video_codec, audio_codec, checksum,
                created_at, updated_at
            )
            VALUES (?, ?, 'orphan.mp4', '/media/orphan.mp4', 1280, 720, 25.0,
                    1000, 'h264', NULL, 'feed01', ?, ?)
            """,
            (uuid4().hex, uuid4().hex, timestamp, timestamp),
        )


def test_foreign_key_check_is_clean_on_fresh_database(engine: Engine) -> None:
    """A freshly migrated database has no foreign key violations."""
    result = check_foreign_keys(engine)

    assert result.is_clean
    assert result.violations == ()


def test_foreign_key_check_reports_violations(
    database_path: Path, engine: Engine
) -> None:
    """A row pointing at a missing parent is reported as a violation."""
    _plant_orphan_video(database_path)

    result = check_foreign_keys(engine)

    assert not result.is_clean
    assert len(result.violations) == 1
    violation = result.violations[0]
    assert violation.table == "videos"
    assert violation.referenced_table == "projects"


def test_orphan_detection_is_clean_on_fresh_database(engine: Engine) -> None:
    """A freshly migrated database has no orphaned rows."""
    result = find_orphan_rows(engine)

    assert result.is_clean
    assert result.orphans == ()


def test_orphan_detection_finds_planted_orphan(
    database_path: Path, engine: Engine
) -> None:
    """A video without its project is reported as an orphan."""
    _plant_orphan_video(database_path)

    result = find_orphan_rows(engine)

    assert not result.is_clean
    assert len(result.orphans) == 1
    report = result.orphans[0]
    assert report.table == "videos"
    assert report.column == "project_id"
    assert report.referenced_table == "projects"
    assert report.row_count == 1


def test_expired_cache_cleanup_removes_only_expired_rows(engine: Engine) -> None:
    """Only expired cache entries are purged; user data is untouched."""
    now = utc_now()
    with engine.begin() as connection:
        connection.execute(
            insert(Project).values(name="Keep", root_path="/projects/keep")
        )
        connection.execute(
            insert(CacheEntry).values(
                cache_key="expired",
                cache_type="metadata",
                expires_at=now - timedelta(hours=1),
            )
        )
        connection.execute(
            insert(CacheEntry).values(
                cache_key="fresh",
                cache_type="metadata",
                expires_at=now + timedelta(hours=1),
            )
        )
        connection.execute(
            insert(CacheEntry).values(
                cache_key="permanent",
                cache_type="metadata",
                expires_at=None,
            )
        )

    result = clean_expired_cache_entries(engine, now=now)

    assert result.removed_count == 1
    with engine.connect() as connection:
        remaining = set(connection.execute(select(CacheEntry.cache_key)).scalars())
        project_count = connection.execute(
            select(func.count()).select_from(Project)
        ).scalar_one()
    assert remaining == {"fresh", "permanent"}
    assert project_count == 1


def test_expired_cache_cleanup_is_noop_on_fresh_database(engine: Engine) -> None:
    """Cleaning an empty cache removes nothing."""
    result = clean_expired_cache_entries(engine)

    assert result.removed_count == 0
