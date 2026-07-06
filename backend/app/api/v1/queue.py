"""Queue control and status endpoints (part 20, Queue).

Every action here is a thin HTTP wrapper around the ``Scheduler`` control
surface exposed by ``backend.app.application.commands.queue`` — no
scheduling or state-machine logic lives in this module. Part 20 names
these routes at the queue level (``/queue/start``, not ``/jobs/{id}/start``);
since the underlying commands all act on one job, this module accepts the
target job id in the request body (judgment call — reported to the lead:
the handbook does not specify a payload shape for these five routes).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.api.v1.jobs import JobData, job_to_data
from backend.app.application.commands import queue as queue_commands
from backend.app.application.errors import JobNotFoundError
from backend.app.application.queries import queue as queue_queries
from backend.app.domain.errors import InvalidJobTransitionError

router = APIRouter(prefix="/queue", tags=["queue"])

_TRANSITION_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
    status.HTTP_409_CONFLICT: {"model": ErrorResponse},
}


class JobIdRequest(BaseModel):
    """Payload identifying the job a queue action applies to."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID


class QueueStatusData(BaseModel):
    """Queue occupancy snapshot (part 20, ``GET /queue/status``)."""

    counts_by_status: dict[str, int]
    running_job_ids: dict[str, list[UUID]]
    waiting_count: int


def _to_status_data(snapshot: queue_queries.QueueStatus) -> QueueStatusData:
    """Map a queue-status snapshot to its API representation."""
    return QueueStatusData(
        counts_by_status=snapshot.counts_by_status,
        running_job_ids={
            kind: list(ids) for kind, ids in snapshot.running_job_ids.items()
        },
        waiting_count=snapshot.waiting_count,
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


def _queue_busy(exc: InvalidJobTransitionError) -> HTTPException:
    """Build the structured 409 error for an illegal queue-action state."""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "QUEUE_BUSY",
            "message": (
                f"Job cannot move from {exc.current!r} to {exc.target!r} "
                "right now."
            ),
            "recoverable": True,
        },
    )


@router.post(
    "/start",
    response_model=SuccessResponse[JobData],
    responses=_TRANSITION_ERROR_RESPONSES,
    summary="Submit a created job for validation and queueing",
)
async def start_job(payload: JobIdRequest) -> SuccessResponse[JobData]:
    """Move a job from ``created`` through ``validating`` into ``waiting``."""
    try:
        job = await queue_commands.enqueue_job(payload.job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    except InvalidJobTransitionError as exc:
        raise _queue_busy(exc) from exc
    return SuccessResponse(data=job_to_data(job))


@router.post(
    "/pause",
    response_model=SuccessResponse[None],
    responses=_TRANSITION_ERROR_RESPONSES,
    summary="Ask a running job to pause once its current stage finishes",
)
async def pause_job(payload: JobIdRequest) -> SuccessResponse[None]:
    """Request a cooperative pause of a running job."""
    try:
        await queue_commands.request_pause(payload.job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    except InvalidJobTransitionError as exc:
        raise _queue_busy(exc) from exc
    return SuccessResponse(data=None)


@router.post(
    "/resume",
    response_model=SuccessResponse[JobData],
    responses=_TRANSITION_ERROR_RESPONSES,
    summary="Resume a paused job",
)
async def resume_job(payload: JobIdRequest) -> SuccessResponse[JobData]:
    """Resume a paused job (``paused`` -> ``waiting``; ADR-0008's resumed event)."""
    try:
        job = await queue_commands.request_resume(payload.job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    except InvalidJobTransitionError as exc:
        raise _queue_busy(exc) from exc
    return SuccessResponse(data=job_to_data(job))


@router.post(
    "/cancel",
    response_model=SuccessResponse[None],
    responses=_TRANSITION_ERROR_RESPONSES,
    summary="Cancel a job",
)
async def cancel_job(payload: JobIdRequest) -> SuccessResponse[None]:
    """Cancel a job: immediately if only queued, cooperatively if running."""
    try:
        await queue_commands.request_cancel(payload.job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    except InvalidJobTransitionError as exc:
        raise _queue_busy(exc) from exc
    return SuccessResponse(data=None)


@router.post(
    "/retry",
    response_model=SuccessResponse[JobData],
    responses=_TRANSITION_ERROR_RESPONSES,
    summary="Manually requeue a failed job",
)
async def retry_job(payload: JobIdRequest) -> SuccessResponse[JobData]:
    """Manually requeue a job regardless of the retry policy's classification."""
    try:
        job = await queue_commands.request_retry(payload.job_id)
    except JobNotFoundError as exc:
        raise _job_not_found() from exc
    except InvalidJobTransitionError as exc:
        raise _queue_busy(exc) from exc
    return SuccessResponse(data=job_to_data(job))


@router.get(
    "/status",
    response_model=SuccessResponse[QueueStatusData],
    summary="Report queue occupancy",
)
def get_queue_status() -> SuccessResponse[QueueStatusData]:
    """Return job counts by status and which jobs occupy running slots."""
    return SuccessResponse(data=_to_status_data(queue_queries.get_queue_status()))
