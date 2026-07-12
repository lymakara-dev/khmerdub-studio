"""SQLite implementation of the job repository."""

from uuid import UUID

from sqlalchemy import delete, select

from backend.app.domain.entities.job import Job, RenderJob, StageCheckpoint
from backend.app.domain.repositories.job import JobRepository
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository
from backend.app.infrastructure.database.repositories.deletion import (
    delete_job_subtrees,
)


def _to_domain(model: models.Job) -> Job:
    """Map a job row to its domain entity."""
    return Job(
        video_id=model.video_id,
        status=model.status,
        stage=model.stage,
        progress=model.progress,
        priority=model.priority,
        retry_count=model.retry_count,
        error_code=model.error_code,
        error_message=model.error_message,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _checkpoint_to_domain(model: models.StageCheckpoint) -> StageCheckpoint:
    """Map a stage-checkpoint row to its domain entity."""
    return StageCheckpoint(
        job_id=model.job_id,
        stage=model.stage,
        completed=model.completed,
        duration_ms=model.duration_ms,
        metadata_json=model.metadata_json,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _render_job_to_domain(model: models.RenderJob) -> RenderJob:
    """Map a render-job row to its domain entity."""
    return RenderJob(
        job_id=model.job_id,
        encoder=model.encoder,
        preset=model.preset,
        output_path=model.output_path,
        completed=model.completed,
        render_duration_ms=model.render_duration_ms,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqliteJobRepository(SqliteRepository, JobRepository):
    """SQLite-backed persistence for the job aggregate."""

    def save(self, job: Job) -> Job:
        """Insert or update a job and return the persisted state."""
        model = self._session.get(models.Job, job.id)
        if model is None:
            model = models.Job(id=job.id)
            self._session.add(model)
        model.video_id = job.video_id
        model.status = job.status
        model.stage = job.stage
        model.progress = job.progress
        model.priority = job.priority
        model.retry_count = job.retry_count
        model.error_code = job.error_code
        model.error_message = job.error_message
        self._session.flush()
        return _to_domain(model)

    def get(self, job_id: UUID) -> Job | None:
        """Return the job with the given identifier, if present."""
        model = self._session.get(models.Job, job_id)
        return None if model is None else _to_domain(model)

    def list_all(self) -> list[Job]:
        """Return every job ordered by creation time (part 20, ``GET /jobs``)."""
        statement = select(models.Job).order_by(models.Job.created_at, models.Job.id)
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def list_for_video(self, video_id: UUID) -> list[Job]:
        """Return a video's jobs ordered by creation time."""
        statement = (
            select(models.Job)
            .where(models.Job.video_id == video_id)
            .order_by(models.Job.created_at, models.Job.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def list_by_status(self, status: str) -> list[Job]:
        """Return jobs in the given status ordered by creation time."""
        statement = (
            select(models.Job)
            .where(models.Job.status == status)
            .order_by(models.Job.created_at, models.Job.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def list_waiting(self) -> list[Job]:
        """Return waiting jobs ordered by priority desc, then created_at asc."""
        statement = (
            select(models.Job)
            .where(models.Job.status == JobStatus.WAITING.value)
            .order_by(
                models.Job.priority.desc(),
                models.Job.created_at,
                models.Job.id,
            )
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def list_unfinished(self) -> list[Job]:
        """Return jobs left ``running`` or ``validating`` by an unclean stop."""
        statement = (
            select(models.Job)
            .where(
                models.Job.status.in_(
                    (JobStatus.RUNNING.value, JobStatus.VALIDATING.value)
                )
            )
            .order_by(models.Job.created_at, models.Job.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def delete(self, job_id: UUID) -> None:
        """Delete a job and all dependent rows in dependency order."""
        job_ids = select(models.Job.id).where(models.Job.id == job_id)
        delete_job_subtrees(self._session, job_ids)
        self._session.flush()

    def save_checkpoint(self, checkpoint: StageCheckpoint) -> StageCheckpoint:
        """Insert or update a stage checkpoint and return the persisted state."""
        model = self._session.get(models.StageCheckpoint, checkpoint.id)
        if model is None:
            model = models.StageCheckpoint(id=checkpoint.id)
            self._session.add(model)
        model.job_id = checkpoint.job_id
        model.stage = checkpoint.stage
        model.completed = checkpoint.completed
        model.duration_ms = checkpoint.duration_ms
        model.metadata_json = checkpoint.metadata_json
        self._session.flush()
        return _checkpoint_to_domain(model)

    def get_checkpoint(self, job_id: UUID, stage: str) -> StageCheckpoint | None:
        """Return the most recent checkpoint for a job stage, if present."""
        statement = (
            select(models.StageCheckpoint)
            .where(
                models.StageCheckpoint.job_id == job_id,
                models.StageCheckpoint.stage == stage,
            )
            .order_by(
                models.StageCheckpoint.created_at.desc(),
                models.StageCheckpoint.id,
            )
            .limit(1)
        )
        model = self._session.scalars(statement).first()
        return None if model is None else _checkpoint_to_domain(model)

    def list_checkpoints(self, job_id: UUID) -> list[StageCheckpoint]:
        """Return a job's stage checkpoints ordered by creation time."""
        statement = (
            select(models.StageCheckpoint)
            .where(models.StageCheckpoint.job_id == job_id)
            .order_by(
                models.StageCheckpoint.created_at, models.StageCheckpoint.id
            )
        )
        return [
            _checkpoint_to_domain(model) for model in self._session.scalars(statement)
        ]

    def list_recent_checkpoints(self, *, limit: int) -> list[StageCheckpoint]:
        """Return the most recently created checkpoints across every job."""
        statement = (
            select(models.StageCheckpoint)
            .order_by(
                models.StageCheckpoint.created_at.desc(),
                models.StageCheckpoint.id.desc(),
            )
            .limit(limit)
        )
        return [
            _checkpoint_to_domain(model) for model in self._session.scalars(statement)
        ]

    def save_render_job(self, render_job: RenderJob) -> RenderJob:
        """Insert or update a render job and return the persisted state."""
        model = self._session.get(models.RenderJob, render_job.id)
        if model is None:
            model = models.RenderJob(id=render_job.id)
            self._session.add(model)
        model.job_id = render_job.job_id
        model.encoder = render_job.encoder
        model.preset = render_job.preset
        model.output_path = render_job.output_path
        model.completed = render_job.completed
        model.render_duration_ms = render_job.render_duration_ms
        self._session.flush()
        return _render_job_to_domain(model)

    def list_render_jobs(self, job_id: UUID) -> list[RenderJob]:
        """Return a job's render jobs ordered by creation time."""
        statement = (
            select(models.RenderJob)
            .where(models.RenderJob.job_id == job_id)
            .order_by(models.RenderJob.created_at, models.RenderJob.id)
        )
        return [
            _render_job_to_domain(model) for model in self._session.scalars(statement)
        ]

    def delete_render_jobs_for_job(self, job_id: UUID) -> None:
        """Bulk-delete every ``RenderJob`` row belonging to a job.

        The narrow delete backing the ``RenderingWorker``'s replacement
        persistence (ADR-0016; the same posture as Phase 13's
        ``delete_tts_outputs_for_transcript``): only the job's render
        rows are removed — never the job itself or its checkpoints. A
        no-op when the job has no render jobs.
        """
        self._session.execute(
            delete(models.RenderJob).where(models.RenderJob.job_id == job_id)
        )
        self._session.flush()
