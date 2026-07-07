"""Real ``ValidateWorker``/``ExtractAudioWorker`` tests (Phase 8, ADR-0010).

Uses a real, migrated, temp-file SQLite database exactly like
``test_scheduler.py`` and real tiny media rendered by ffmpeg at test time
(part 14, Test Data). Workers are invoked directly (not through the
``Scheduler``) so each test controls the job/video state precisely.
"""

import asyncio
import json
from collections.abc import Callable, Generator
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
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
from backend.app.infrastructure.ffmpeg.audio_extraction import AudioExtractionError
from backend.app.workers.context import StageContext
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.stage import StageOutcome
from backend.app.workers.validate_worker import ValidateWorker


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[Settings]:
    """Initialize an isolated migrated database per test.

    ``data_directory`` here matches the top-level ``conftest.py``'s
    ``_isolated_process_settings`` fixture (both anchor to the same
    per-test ``tmp_path``), which is what actually isolates the process-
    wide cached ``get_settings()`` that ``ExtractAudioWorker`` calls
    directly (ADR-0010: "read the directory from get_settings()").
    """
    database_path = tmp_path / "workers.sqlite3"
    settings = Settings(
        database_url=f"sqlite:///{database_path}",
        data_directory=tmp_path / "data",
    )
    initialize_database(settings)
    yield settings
    dispose_database()


def _seed_video(source_path: Path, *, audio_codec: str | None) -> UUID:
    """Persist a project and one video, returning the video's id."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename=source_path.name,
                source_path=str(source_path),
                width=64,
                height=48,
                fps=10.0,
                duration_ms=500,
                video_codec="h264",
                audio_codec=audio_codec,
                checksum="abc123",
            )
        )
        return video.id


def _seed_job(video_id: UUID, *, stage: Stage) -> UUID:
    """Persist a job for the video at the given stage, returning its id."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.RUNNING.value,
                stage=stage.value,
            )
        )
        return job.id


def _make_context(job_id: UUID, stage: Stage) -> StageContext:
    """Build a minimal, no-op-progress ``StageContext`` for direct worker runs."""
    return StageContext(
        job_id=job_id,
        stage=stage,
        attempt=1,
        report_progress=lambda _fraction: None,
        is_cancelled=lambda: False,
    )


# -- ValidateWorker ---------------------------------------------------------


def test_validate_worker_completes_when_source_file_exists(tmp_path: Path) -> None:
    """A present, readable source file validates successfully."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    result = asyncio.run(
        ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
    )

    assert result.outcome is StageOutcome.COMPLETED
    assert result.error_code is None


def test_validate_worker_fails_when_source_file_missing(tmp_path: Path) -> None:
    """A deleted/missing source file fails non-retryably."""
    source = tmp_path / "missing.mp4"
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    result = asyncio.run(
        ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "SOURCE_FILE_MISSING"


def test_validate_worker_fails_when_source_file_unreadable(tmp_path: Path) -> None:
    """A present but unreadable source file fails non-retryably."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    source.chmod(0o000)
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    try:
        result = asyncio.run(
            ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
        )
    finally:
        source.chmod(0o644)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "SOURCE_FILE_MISSING"


# -- ExtractAudioWorker ------------------------------------------------------


def test_extract_audio_worker_success_persists_audio_and_waveform_assets(
    database: Settings,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """A video with an audio track gets ``audio`` and ``waveform`` assets."""
    source = make_sample_video(tmp_path / "clip.mp4", duration=0.5, with_audio=True)
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    assets_by_type = {asset.asset_type: asset for asset in assets}
    assert set(assets_by_type) == {"audio", "waveform"}

    media_dir = database.data_directory / "media" / str(video_id)
    audio_path = Path(assets_by_type["audio"].file_path)
    waveform_path = Path(assets_by_type["waveform"].file_path)
    assert audio_path == media_dir / "audio.wav"
    assert waveform_path == media_dir / "waveform.json"
    assert audio_path.is_file()
    payload = json.loads(waveform_path.read_text())
    assert payload["peaks"]


def test_extract_audio_worker_skips_when_no_audio_track(tmp_path: Path) -> None:
    """A video with no audio track completes with zero generated assets."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    assert assets == []


def test_extract_audio_worker_corrupt_media_reports_invalid_media(
    tmp_path: Path,
) -> None:
    """A corrupt/truncated source file fails with ``INVALID_MEDIA``."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)
    video_id = _seed_video(corrupt, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


def test_extract_audio_worker_timeout_reports_timeout_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subprocess timeout during extraction reports the ``TIMEOUT`` code."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    def _raise_timeout(*_args: object, **_kwargs: object) -> None:
        raise AudioExtractionError("ffmpeg audio extraction timed out", timed_out=True)

    monkeypatch.setattr(
        "backend.app.workers.extract_audio_worker.extract_audio", _raise_timeout
    )

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "TIMEOUT"
