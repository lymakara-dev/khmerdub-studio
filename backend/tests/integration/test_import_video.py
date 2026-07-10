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
from backend.app.application.queue.engine import (
    dispose_queue_engine,
    initialize_queue_engine,
)
from backend.app.config import Settings
from backend.app.domain.entities.project import Project
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)
from backend.app.infrastructure.ffmpeg.thumbnail import (
    ThumbnailExtractionError,
    extract_thumbnail,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[Settings]:
    """Initialize an isolated migrated database and queue engine per test.

    ``import_videos``/``delete_video`` now generate real files under
    ``Settings.data_directory`` (Phase 8, ADR-0010) and call ``create_job``,
    which publishes onto the queue engine's event bus — so this fixture
    also initializes the queue engine, matching how the real app wires
    both at startup (``backend.app.main.create_app``). ``data_directory``
    here matches the top-level ``conftest.py``'s
    ``_isolated_process_settings`` fixture (both anchor to the same
    per-test ``tmp_path``), which is what actually isolates the process-
    wide cached ``get_settings()`` that ``import_videos``/the workers call
    directly (ADR-0010: "read the directory from get_settings()").
    """
    database_path = tmp_path / "application.sqlite3"
    settings = Settings(
        database_url=f"sqlite:///{database_path}",
        data_directory=tmp_path / "data",
    )
    initialize_database(settings)
    initialize_queue_engine(settings)
    yield settings
    dispose_queue_engine()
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


# -- Phase 8, ADR-0010: thumbnail generation + automatic job creation ------


def test_import_generates_thumbnail_and_creates_job(
    database: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A successfully imported video gets a thumbnail asset and a created job."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")

    imported = import_videos(project_id, [str(video_path)]).imported[0]

    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(imported.id)
    thumbnails = [asset for asset in assets if asset.asset_type == "thumbnail"]
    assert len(thumbnails) == 1
    thumbnail_path = Path(thumbnails[0].file_path)
    assert thumbnail_path.is_file()
    assert thumbnail_path.parent == database.data_directory / "media" / str(
        imported.id
    )

    with session_scope() as session:
        jobs = SqliteJobRepository(session).list_for_video(imported.id)
    assert len(jobs) == 1
    assert jobs[0].status == JobStatus.CREATED.value
    assert jobs[0].stage == Stage.VALIDATE.value


def test_import_succeeds_even_if_job_creation_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """A ``create_job`` failure is logged, not raised; the import still lands."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")

    def _raise_job_creation_failure(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated job-creation failure")

    monkeypatch.setattr(
        "backend.app.application.commands.video.create_job",
        _raise_job_creation_failure,
    )

    result = import_videos(project_id, [str(video_path)])

    assert result.skipped == []
    assert len(result.imported) == 1
    with session_scope() as session:
        jobs = SqliteJobRepository(session).list_for_video(result.imported[0].id)
    assert jobs == []


def test_import_succeeds_even_if_thumbnail_generation_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """A thumbnail-generation failure is logged, not raised; import still lands."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")

    def _raise_thumbnail_failure(*_args: object, **_kwargs: object) -> None:
        raise ThumbnailExtractionError("simulated failure")

    monkeypatch.setattr(
        "backend.app.application.commands.video.extract_thumbnail",
        _raise_thumbnail_failure,
    )

    result = import_videos(project_id, [str(video_path)])

    assert len(result.imported) == 1
    imported = result.imported[0]
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(imported.id)
    assert all(asset.asset_type != "thumbnail" for asset in assets)

    with session_scope() as session:
        jobs = SqliteJobRepository(session).list_for_video(imported.id)
    assert len(jobs) == 1


def test_delete_video_removes_media_directory(
    database: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Deleting a video best-effort removes its generated-assets directory."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")
    imported = import_videos(project_id, [str(video_path)]).imported[0]

    media_dir = database.data_directory / "media" / str(imported.id)
    assert media_dir.is_dir()

    delete_video(imported.id)

    assert not media_dir.exists()


# -- Phase 17, ADR-0017: project thumbnail assignment ----------------------


def _project_thumbnail_path(project_id: UUID) -> str | None:
    """Return the project's stored ``thumbnail_path``."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).get(project_id)
    assert project is not None
    return project.thumbnail_path


def _video_thumbnail_path(video_id: UUID) -> str:
    """Return the file path of the video's single thumbnail asset."""
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    thumbnails = [asset for asset in assets if asset.asset_type == "thumbnail"]
    assert len(thumbnails) == 1
    return thumbnails[0].file_path


def test_import_assigns_project_thumbnail(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A successful import points the project at the video's thumbnail."""
    project_id = _create_project()
    video_path = make_sample_video(tmp_path / "clip.mp4")

    imported = import_videos(project_id, [str(video_path)]).imported[0]

    thumbnail_path = _project_thumbnail_path(project_id)
    assert thumbnail_path == _video_thumbnail_path(imported.id)
    assert thumbnail_path is not None
    assert Path(thumbnail_path).is_file()


def test_import_newest_video_wins_project_thumbnail(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A later import replaces the project thumbnail with the newest video's."""
    project_id = _create_project()
    first_path = make_sample_video(tmp_path / "first.mp4", duration=0.4)
    second_path = make_sample_video(tmp_path / "second.mp4", duration=0.6)

    first = import_videos(project_id, [str(first_path)]).imported[0]
    assert _project_thumbnail_path(project_id) == _video_thumbnail_path(first.id)

    second = import_videos(project_id, [str(second_path)]).imported[0]

    assert _project_thumbnail_path(project_id) == _video_thumbnail_path(second.id)


def test_import_skips_degraded_thumbnail_video_as_candidate(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """The newest import without a thumbnail falls back to the newest that has one."""
    project_id = _create_project()
    older_path = make_sample_video(tmp_path / "older.mp4", duration=0.4)
    newest_path = make_sample_video(tmp_path / "newest.mp4", duration=0.6)

    def _degrade_newest(
        source_path: Path, output_path: Path, *, timestamp_ms: int
    ) -> None:
        if source_path.name == "newest.mp4":
            raise ThumbnailExtractionError("simulated failure")
        extract_thumbnail(source_path, output_path, timestamp_ms=timestamp_ms)

    monkeypatch.setattr(
        "backend.app.application.commands.video.extract_thumbnail",
        _degrade_newest,
    )

    result = import_videos(project_id, [str(older_path), str(newest_path)])

    assert len(result.imported) == 2
    older = next(video for video in result.imported if video.filename == "older.mp4")
    assert _project_thumbnail_path(project_id) == _video_thumbnail_path(older.id)


def test_all_degraded_import_leaves_project_thumbnail_unchanged(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """A batch with no thumbnail candidates never touches the project row."""
    project_id = _create_project()
    first_path = make_sample_video(tmp_path / "first.mp4", duration=0.4)
    import_videos(project_id, [str(first_path)])
    existing = _project_thumbnail_path(project_id)
    assert existing is not None

    def _always_degrade(*_args: object, **_kwargs: object) -> None:
        raise ThumbnailExtractionError("simulated failure")

    monkeypatch.setattr(
        "backend.app.application.commands.video.extract_thumbnail",
        _always_degrade,
    )
    second_path = make_sample_video(tmp_path / "second.mp4", duration=0.6)

    result = import_videos(project_id, [str(second_path)])

    assert len(result.imported) == 1
    assert _project_thumbnail_path(project_id) == existing


def test_delete_video_reassigns_project_thumbnail_then_nulls_it(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Deleting the thumbnail's source reassigns; deleting the last nulls."""
    project_id = _create_project()
    first_path = make_sample_video(tmp_path / "first.mp4", duration=0.4)
    second_path = make_sample_video(tmp_path / "second.mp4", duration=0.6)
    first = import_videos(project_id, [str(first_path)]).imported[0]
    second = import_videos(project_id, [str(second_path)]).imported[0]
    first_thumbnail = _video_thumbnail_path(first.id)

    delete_video(second.id)
    assert _project_thumbnail_path(project_id) == first_thumbnail

    delete_video(first.id)
    assert _project_thumbnail_path(project_id) is None


def test_delete_of_non_candidate_video_keeps_project_thumbnail(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Deleting an older, non-thumbnail video leaves the pointer intact."""
    project_id = _create_project()
    first_path = make_sample_video(tmp_path / "first.mp4", duration=0.4)
    second_path = make_sample_video(tmp_path / "second.mp4", duration=0.6)
    first = import_videos(project_id, [str(first_path)]).imported[0]
    second = import_videos(project_id, [str(second_path)]).imported[0]
    second_thumbnail = _video_thumbnail_path(second.id)

    delete_video(first.id)

    assert _project_thumbnail_path(project_id) == second_thumbnail
