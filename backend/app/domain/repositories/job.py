"""Job repository interface."""

from abc import ABC, abstractmethod
from uuid import UUID

from backend.app.domain.entities.job import Job, RenderJob, StageCheckpoint


class JobRepository(ABC):
    """Persistence boundary for the job aggregate.

    Covers jobs, their stage checkpoints, and their render jobs
    (part 19 ERD: jobs own stage checkpoints and render jobs).
    """

    @abstractmethod
    def save(self, job: Job) -> Job:
        """Insert or update a job and return the persisted state."""

    @abstractmethod
    def get(self, job_id: UUID) -> Job | None:
        """Return the job with the given identifier, if present."""

    @abstractmethod
    def list_all(self) -> list[Job]:
        """Return every job ordered by creation time (part 20, ``GET /jobs``)."""

    @abstractmethod
    def list_for_video(self, video_id: UUID) -> list[Job]:
        """Return a video's jobs ordered by creation time."""

    @abstractmethod
    def list_by_status(self, status: str) -> list[Job]:
        """Return jobs in the given status ordered by creation time."""

    @abstractmethod
    def list_waiting(self) -> list[Job]:
        """Return waiting jobs ordered by priority desc, then created_at asc.

        This is the scheduler's selection order (part 10, Scheduler:
        "Select next job ... Respect priorities").
        """

    @abstractmethod
    def list_unfinished(self) -> list[Job]:
        """Return jobs left ``running`` or ``validating`` by an unclean stop.

        Used by startup recovery to find jobs interrupted mid-execution
        (part 10, Failure Recovery: "Detect unfinished jobs").
        """

    @abstractmethod
    def delete(self, job_id: UUID) -> None:
        """Delete a job and all dependent rows in dependency order.

        The operation is a no-op when the job does not exist.
        """

    @abstractmethod
    def save_checkpoint(self, checkpoint: StageCheckpoint) -> StageCheckpoint:
        """Insert or update a stage checkpoint and return the persisted state."""

    @abstractmethod
    def get_checkpoint(self, job_id: UUID, stage: str) -> StageCheckpoint | None:
        """Return the most recent checkpoint for a job stage, if present."""

    @abstractmethod
    def list_checkpoints(self, job_id: UUID) -> list[StageCheckpoint]:
        """Return a job's stage checkpoints ordered by creation time."""

    @abstractmethod
    def list_recent_checkpoints(self, *, limit: int) -> list[StageCheckpoint]:
        """Return the most recently created checkpoints across every job.

        Ordered most-recent-first, capped at ``limit``. Backs ``GET
        /system/metrics``'s provider-latency figure (ADR-0020, part 15
        Monitoring): a bounded recent sample is enough for a rolling
        per-stage average, so this deliberately does not scan the whole
        table.
        """

    @abstractmethod
    def save_render_job(self, render_job: RenderJob) -> RenderJob:
        """Insert or update a render job and return the persisted state."""

    @abstractmethod
    def list_render_jobs(self, job_id: UUID) -> list[RenderJob]:
        """Return a job's render jobs ordered by creation time."""

    @abstractmethod
    def delete_render_jobs_for_job(self, job_id: UUID) -> None:
        """Bulk-delete every ``RenderJob`` row belonging to a job.

        Used by Phase 16 WP-2's ``RenderingWorker`` re-run-replace
        (ADR-0016), the same narrow-delete posture as Phase 13's
        ``delete_tts_outputs_for_transcript``: deliberately narrower
        than :meth:`delete` — it must **not** touch the job row itself,
        its checkpoints, or any other dependent rows, only its render
        jobs. A render re-run replaces the render record, not the job
        that produced it. A no-op when the job has no render jobs.
        """
