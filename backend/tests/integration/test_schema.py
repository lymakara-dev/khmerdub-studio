"""Schema-level constraint tests for the part 19 tables."""

from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.infrastructure.database.models import (
    Job,
    Project,
    Speaker,
    Transcript,
    Video,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    get_database_session,
    initialize_database,
)


@pytest.fixture
def session(tmp_path: Path) -> Generator[Session]:
    """Provide a session bound to a freshly migrated SQLite database."""
    database_path = tmp_path / "application.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    session_generator = get_database_session()
    database_session = next(session_generator)
    yield database_session
    session_generator.close()
    dispose_database()


def _make_project() -> Project:
    """Return a persistable project row."""
    return Project(name="Demo", root_path="/projects/demo")


def _make_video(project: Project, checksum: str = "abc123") -> Video:
    """Return a persistable video row attached to the supplied project."""
    return Video(
        project_id=project.id,
        filename="episode.mp4",
        source_path="/projects/demo/episode.mp4",
        width=1920,
        height=1080,
        fps=29.97,
        duration_ms=90_000,
        video_codec="h264",
        audio_codec="aac",
        checksum=checksum,
    )


def test_foreign_keys_are_enforced(session: Session) -> None:
    """Inserting a video with an unknown project is rejected."""
    session.add(
        Video(
            project_id=uuid4(),
            filename="orphan.mp4",
            source_path="/nowhere/orphan.mp4",
            width=1280,
            height=720,
            fps=25.0,
            duration_ms=1_000,
            video_codec="h264",
            audio_codec=None,
            checksum="feed01",
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_video_checksum_is_unique_per_project(session: Session) -> None:
    """Two videos with the same checksum in one project are rejected."""
    project = _make_project()
    session.add(project)
    session.flush()
    session.add(_make_video(project, checksum="same"))
    session.add(_make_video(project, checksum="same"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_speaker_label_is_unique_per_transcript(session: Session) -> None:
    """Two speakers with the same label in one transcript are rejected."""
    project = _make_project()
    session.add(project)
    session.flush()
    video = _make_video(project)
    session.add(video)
    session.flush()
    transcript = Transcript(
        video_id=video.id,
        provider="faster-whisper",
        language="en",
        raw_json="{}",
    )
    session.add(transcript)
    session.flush()
    session.add(Speaker(transcript_id=transcript.id, label="SPEAKER_00"))
    session.add(Speaker(transcript_id=transcript.id, label="SPEAKER_00"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_video_delete_is_restricted_while_jobs_exist(session: Session) -> None:
    """Deleting a video that still owns an active job is rejected."""
    project = _make_project()
    session.add(project)
    session.flush()
    video = _make_video(project)
    session.add(video)
    session.flush()
    session.add(Job(video_id=video.id, status="running", stage="transcribe"))
    session.commit()

    with pytest.raises(IntegrityError):
        session.execute(delete(Video).where(Video.id == video.id))
        session.commit()
