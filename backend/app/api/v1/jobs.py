"""Job listing and detail endpoints (part 20, Jobs)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.errors import JobNotFoundError
from backend.app.application.queries import queue as queue_queries
from backend.app.domain.entities.job import Job, RenderJob, StageCheckpoint
from backend.app.domain.value_objects.job_status import JobStatus

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobData(BaseModel):
    """Public representation of a stored job (part 19, jobs)."""

    id: UUID
    video_id: UUID
    status: str
    stage: str
    progress: float
    priority: int
    retry_count: int
    error_code: str | None
    error_message: str | None
    created_at: datetime | None
    updated_at: datetime | None


class JobStageData(BaseModel):
    """One stage checkpoint for a job (part 19, stage_checkpoints)."""

    stage: str
    completed: bool
    duration_ms: int | None
    metadata_json: str | None
    created_at: datetime | None
    updated_at: datetime | None


class RenderJobData(BaseModel):
    """One render record for a job (part 19, render_jobs; ADR-0016).

    Metadata only — ``output_path`` is an application-managed path under
    the app's own data directory (never a user-personal path), returned so
    the user can find the rendered MP4 on disk. The file's bytes are
    deliberately NOT delivered here (no ADR-0010 base64: a rendered MP4 is
    orders of magnitude too large to ship over IPC).
    """

    id: UUID
    job_id: UUID
    encoder: str
    preset: str
    output_path: str
    completed: bool
    render_duration_ms: int | None
    created_at: datetime | None
    updated_at: datetime | None


class JobLogData(BaseModel):
    """One synthesized entry in a job's log history.

    Built from stage checkpoints and the job's own terminal error fields
    (see ``queue_queries.list_job_logs`` for why this is synthesized rather
    than read from a persisted per-job log stream).
    """

    timestamp: datetime
    level: str
    stage: str | None
    message: str


def job_to_data(job: Job) -> JobData:
    """Map a job entity to its API representation."""
    return JobData(
        id=job.id,
        video_id=job.video_id,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        priority=job.priority,
        retry_count=job.retry_count,
        error_code=job.error_code,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _stage_to_data(checkpoint: StageCheckpoint) -> JobStageData:
    """Map a stage checkpoint entity to its API representation."""
    return JobStageData(
        stage=checkpoint.stage,
        completed=checkpoint.completed,
        duration_ms=checkpoint.duration_ms,
        metadata_json=checkpoint.metadata_json,
        created_at=checkpoint.created_at,
        updated_at=checkpoint.updated_at,
    )


def _render_job_to_data(render_job: RenderJob) -> RenderJobData:
    """Map a render-job entity to its API representation."""
    return RenderJobData(
        id=render_job.id,
        job_id=render_job.job_id,
        encoder=render_job.encoder,
        preset=render_job.preset,
        output_path=render_job.output_path,
        completed=render_job.completed,
        render_duration_ms=render_job.render_duration_ms,
        created_at=render_job.created_at,
        updated_at=render_job.updated_at,
    )


def _log_to_data(entry: queue_queries.JobLogEntry) -> JobLogData:
    """Map a synthesized log entry to its API representation."""
    return JobLogData(
        timestamp=entry.timestamp,
        level=entry.level,
        stage=entry.stage,
        message=entry.message,
    )


def _job_not_found() -> HTTPException:
    """Build the structured 404 error for a missing job."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "JOB_NOT_FOUND",
            "message": "The requested job does not exist.",
            "recoverable": True,
        },
    )


@router.get(
    "",
    response_model=SuccessResponse[list[JobData]],
    summary="List jobs, optionally filtered by status",
)
def list_jobs(
    status_filter: Annotated[JobStatus | None, Query(alias="status")] = None,
) -> SuccessResponse[list[JobData]]:
    """Return every job ordered by creation time.

    Pass ``?status=`` to filter to one of the ADR-0008 status values.
    """
    jobs = queue_queries.list_jobs(status_filter.value if status_filter else None)
    return SuccessResponse(data=[job_to_data(job) for job in jobs])


@router.get(
    "/{job_id}",
    response_model=SuccessResponse[JobData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a job",
)
def get_job(job_id: UUID) -> SuccessResponse[JobData]:
    """Return the job with the supplied identifier."""
    try:
        job = queue_queries.get_job(job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    return SuccessResponse(data=job_to_data(job))


@router.get(
    "/{job_id}/logs",
    response_model=SuccessResponse[list[JobLogData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a job's synthesized log history",
)
def get_job_logs(job_id: UUID) -> SuccessResponse[list[JobLogData]]:
    """Return a job's log history (stage checkpoints plus terminal error)."""
    try:
        entries = queue_queries.list_job_logs(job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    return SuccessResponse(data=[_log_to_data(entry) for entry in entries])


@router.get(
    "/{job_id}/render-jobs",
    response_model=SuccessResponse[list[RenderJobData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a job's render records",
)
def get_job_render_jobs(job_id: UUID) -> SuccessResponse[list[RenderJobData]]:
    """Return a job's render records ordered by creation time (ADR-0016).

    Returns an empty list (not an error) when the job exists but the
    ``rendering`` stage hasn't completed yet. Metadata only — the rendered
    MP4 stays on disk at ``output_path``; no base64 delivery here.
    """
    try:
        render_jobs = queue_queries.list_job_render_jobs(job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    return SuccessResponse(
        data=[_render_job_to_data(render_job) for render_job in render_jobs]
    )


@router.get(
    "/{job_id}/stages",
    response_model=SuccessResponse[list[JobStageData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a job's stage checkpoints",
)
def get_job_stages(job_id: UUID) -> SuccessResponse[list[JobStageData]]:
    """Return a job's stage checkpoints ordered by creation time."""
    try:
        queue_queries.get_job(job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    checkpoints = queue_queries.list_job_checkpoints(job_id)
    return SuccessResponse(
        data=[_stage_to_data(checkpoint) for checkpoint in checkpoints]
    )
