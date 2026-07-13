"""Startup recovery (ADR-0021 WP-2): real ``run_startup_recovery()`` coverage.

``backend.app.application.queue.recovery.run_startup_recovery`` is wired
into ``app.main``'s lifespan and runs on every process start, but had zero
test coverage anywhere in the suite before this file (confirmed by a
repo-wide grep before this phase). These tests simulate an unclean
shutdown by writing job/checkpoint rows directly (no live ``Scheduler``
involved — the crash-then-restart scenario is exactly "a job's rows are
however they were left when the process died"), then call the real
recovery function and assert what it does to those rows.
"""

from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest

from backend.app.application.queue.recovery import run_startup_recovery
from backend.app.config import Settings
from backend.app.domain.entities.job import Job, StageCheckpoint
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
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


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[None]:
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "queue.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield None
    dispose_database()


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id."""
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _seed_interrupted_job(
    video_id: UUID,
    *,
    status: JobStatus,
    stage: Stage,
    completed_stages: tuple[Stage, ...],
) -> UUID:
    """Persist a job stuck in ``status``, with checkpoints for ``completed_stages``.

    Simulates the exact rows a process crash leaves behind: the job row
    still says ``status``/``stage`` (whatever it was at the moment of the
    crash), and every stage that actually finished has a completed
    checkpoint — regardless of what the job row's own ``stage`` column
    says (real crashes can leave these disagreeing, which is exactly what
    ``run_startup_recovery`` reconciles).
    """
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        job = repository.save(
            Job(
                video_id=video_id,
                status=status.value,
                stage=stage.value,
                priority=10,
            )
        )
        for completed_stage in completed_stages:
            repository.save_checkpoint(
                StageCheckpoint(
                    job_id=job.id,
                    stage=completed_stage.value,
                    completed=True,
                    duration_ms=100,
                )
            )
        return job.id


def _get_job(job_id: UUID) -> Job:
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
    assert job is not None
    return job


def test_recovery_resumes_a_running_job_at_its_first_incomplete_stage(
    tmp_path: Path,
) -> None:
    """A job crashed mid-pipeline: recovery requeues it at the right stage."""
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.TRANSLATION,
        completed_stages=(
            Stage.VALIDATE,
            Stage.EXTRACT_AUDIO,
            Stage.SPEECH_RECOGNITION,
            Stage.SPEAKER_DETECTION,
        ),
    )

    report = run_startup_recovery()

    assert report.interrupted_job_ids == (job_id,)
    assert report.resumed_job_ids == (job_id,)
    assert report.completed_job_ids == ()
    assert report.checkpoint_corrections == ()

    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.WAITING.value
    assert recovered.stage == Stage.TRANSLATION.value


def test_recovery_marks_a_job_completed_when_every_stage_already_checkpointed(
    tmp_path: Path,
) -> None:
    """All 9 stages checkpointed, but the final status write never landed.

    The crash happened between the last stage's checkpoint and the
    scheduler's own ``_finish_completed`` status write — recovery finishes
    the job directly rather than re-queuing a job with nothing left to do.
    """
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.EXPORT,
        completed_stages=STAGE_ORDER,
    )

    report = run_startup_recovery()

    assert report.resumed_job_ids == ()
    assert report.completed_job_ids == (job_id,)

    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.COMPLETED.value
    assert recovered.stage == Stage.EXPORT.value
    assert recovered.progress == 100.0


def test_recovery_corrects_a_stale_stage_column_against_real_checkpoints(
    tmp_path: Path,
) -> None:
    """The job row's own ``stage`` lagged behind what actually completed.

    The job row still says ``speech_recognition`` (the stage column was
    never advanced past the crash point), but a checkpoint exists for
    ``speaker_detection`` too — a real scenario if the crash landed
    between ``_checkpoint_stage`` writing the checkpoint and the caller
    advancing to the next stage. Recovery trusts the checkpoints, not the
    stale column, and records the disagreement.

    The correction message reports the checkpoint-*resolved resume
    stage* (the next incomplete stage, ``translation`` — one past the
    last completed checkpoint, ``speaker_detection``), not the name of
    the last-completed stage itself (verified directly against
    ``recovery.py``'s ``_resolve_resume_index``, which builds the
    message from ``resolved_stage = STAGE_ORDER[resume_index]``).
    """
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.RUNNING,
        stage=Stage.SPEECH_RECOGNITION,
        completed_stages=(
            Stage.VALIDATE,
            Stage.EXTRACT_AUDIO,
            Stage.SPEECH_RECOGNITION,
            Stage.SPEAKER_DETECTION,
        ),
    )

    report = run_startup_recovery()

    assert len(report.checkpoint_corrections) == 1
    assert str(job_id) in report.checkpoint_corrections[0]
    assert "speech_recognition" in report.checkpoint_corrections[0]
    assert "translation" in report.checkpoint_corrections[0]

    recovered = _get_job(job_id)
    assert recovered.stage == Stage.TRANSLATION.value


def test_recovery_requeues_a_job_stuck_validating_with_no_checkpoints(
    tmp_path: Path,
) -> None:
    """A job crashed during validation, before any stage checkpoint exists."""
    video_id = _seed_video(tmp_path)
    job_id = _seed_interrupted_job(
        video_id,
        status=JobStatus.VALIDATING,
        stage=Stage.VALIDATE,
        completed_stages=(),
    )

    report = run_startup_recovery()

    assert report.resumed_job_ids == (job_id,)
    recovered = _get_job(job_id)
    assert recovered.status == JobStatus.WAITING.value
    assert recovered.stage == Stage.VALIDATE.value


def test_recovery_leaves_waiting_and_completed_jobs_untouched(
    tmp_path: Path,
) -> None:
    """Recovery only ever touches ``running``/``validating`` jobs (part 10)."""
    video_id = _seed_video(tmp_path)
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        waiting_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.WAITING.value,
                stage=Stage.VALIDATE.value,
                priority=10,
            )
        )
        completed_job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.COMPLETED.value,
                stage=Stage.EXPORT.value,
                priority=10,
                progress=100.0,
            )
        )

    report = run_startup_recovery()

    assert report.interrupted_job_ids == ()
    assert _get_job(waiting_job.id).status == JobStatus.WAITING.value
    assert _get_job(completed_job.id).status == JobStatus.COMPLETED.value
