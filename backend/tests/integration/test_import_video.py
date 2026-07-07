"""``ImportVideo`` command and video query integration tests (ADR-0009).

Uses a real, migrated, temp-file SQLite database exactly like
``test_repositories.py``, and real tiny media rendered by ffmpeg at test
time (part 14, Test Data) rather than checked-in binary fixtures.
"""

from collections.abc import Callable, Generator
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from backend.app.application.commands.video import delete_video, import_videos
from backend.app.application.errors import VideoNotFoundError
from backend.app.application.queries.video import get_video, list_videos
from backend.app.config import Settings
from backend.app.domain.entities.project import Project
from backend.app.infrastructure.database.repositories import SqliteProjectRepository
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[None]:
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "application.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield
    dispose_database()


def _create_project(name: str = "Demo") -> UUID:
    """Persist a project and return its identifier."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name=name, root_path="/projects/demo")
        )
    return project.id


def test_import_single_valid_video(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A single valid path is probed, checksummed, and persisted."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")

    result = import_videos(project_id, [str(video_path)])

    assert result.skipped == []
    assert len(result.imported) == 1
    imported = result.imported[0]
    assert imported.project_id == project_id
    assert imported.filename == "clip.mp4"
    assert imported.width == 64
    assert imported.height == 48
    assert imported.video_codec == "h264"
    assert imported.audio_codec == "aac"

    stored = list_videos(project_id)
    assert [video.id for video in stored] == [imported.id]


def test_import_batch_mixed_valid_invalid_duplicate(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """One call handles valid, invalid, and duplicate paths together."""
    project_id = _create_project()
    valid_a = make_sample_video(tmp_path / "a.mp4")
    valid_b = make_sample_video(tmp_path / "b.mp4", duration=0.3)
    duplicate_of_a = tmp_path / "a_copy.mp4"
    duplicate_of_a.write_bytes(valid_a.read_bytes())
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 10)
    missing = tmp_path / "missing.mp4"

    result = import_videos(
        project_id,
        [
            str(valid_a),
            str(valid_b),
            str(duplicate_of_a),
            str(corrupt),
            str(missing),
        ],
    )

    assert {video.filename for video in result.imported} == {"a.mp4", "b.mp4"}
    skipped_by_path = {skip.path: skip.code for skip in result.skipped}
    assert skipped_by_path[str(duplicate_of_a)] == "DUPLICATE_VIDEO"
    assert skipped_by_path[str(corrupt)] == "INVALID_MEDIA"
    assert skipped_by_path[str(missing)] == "INVALID_MEDIA"
    assert len(list_videos(project_id)) == 2


def test_import_rejects_duplicate_of_existing_project_video(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A path matching an already-persisted checksum is skipped as a duplicate."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")
    first = import_videos(project_id, [str(video_path)])
    assert len(first.imported) == 1

    duplicate_path = tmp_path / "clip_copy.mp4"
    duplicate_path.write_bytes(video_path.read_bytes())
    second = import_videos(project_id, [str(duplicate_path)])

    assert second.imported == []
    assert len(second.skipped) == 1
    assert second.skipped[0].code == "DUPLICATE_VIDEO"
    assert len(list_videos(project_id)) == 1


def test_import_same_content_allowed_across_different_projects(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Duplicate detection is scoped per project (uq_videos_project_id_checksum)."""
    project_a = _create_project("A")
    project_b = _create_project("B")
    video_path = make_sample_video(tmp_path / "clip.mp4")

    result_a = import_videos(project_a, [str(video_path)])
    result_b = import_videos(project_b, [str(video_path)])

    assert len(result_a.imported) == 1
    assert len(result_b.imported) == 1


def test_import_two_distinct_files_both_succeed(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Two files with different content both import with distinct checksums."""
    project_id = _create_project()
    first = make_sample_video(tmp_path / "first.mp4", duration=0.4)
    second = make_sample_video(tmp_path / "second.mp4", duration=0.6)

    result = import_videos(project_id, [str(first), str(second)])

    assert result.skipped == []
    checksums = {video.checksum for video in result.imported}
    assert len(checksums) == 2


def test_get_video_round_trip_and_not_found(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A stored video round-trips by id; an unknown id raises."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")
    imported = import_videos(project_id, [str(video_path)]).imported[0]

    fetched = get_video(imported.id)

    assert fetched.id == imported.id
    with pytest.raises(VideoNotFoundError):
        get_video(uuid4())


def test_delete_video_removes_it_and_rejects_unknown_id(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Deleting a video makes it unreachable; repeat deletes raise."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")
    imported = import_videos(project_id, [str(video_path)]).imported[0]

    delete_video(imported.id)

    with pytest.raises(VideoNotFoundError):
        get_video(imported.id)
    with pytest.raises(VideoNotFoundError):
        delete_video(imported.id)
    with pytest.raises(VideoNotFoundError):
        delete_video(uuid4())
