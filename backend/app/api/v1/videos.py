"""Video import and management endpoints (part 20, Videos; ADR-0009).

Routes are thin wrappers around ``backend.app.application.commands.video``
and ``backend.app.application.queries.video`` — no probing, checksumming,
or deduplication logic lives here (part 05, Application Layer).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.commands import video as video_commands
from backend.app.application.errors import ProjectNotFoundError, VideoNotFoundError
from backend.app.application.queries import video as video_queries
from backend.app.domain.entities.video import Video

router = APIRouter(prefix="/videos", tags=["videos"])


class VideoData(BaseModel):
    """Public representation of a stored video."""

    id: UUID
    project_id: UUID
    filename: str
    width: int
    height: int
    fps: float
    duration_ms: int
    video_codec: str
    audio_codec: str | None
    checksum: str


class VideoImportSkipData(BaseModel):
    """One rejected path from an import batch (ADR-0009)."""

    path: str
    code: str
    message: str


class VideoImportRequest(BaseModel):
    """Payload for a batch video import (ADR-0009)."""

    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    paths: list[str] = Field(min_length=1)


class VideoImportResponseData(BaseModel):
    """Per-path outcome of a video import batch (ADR-0009)."""

    imported: list[VideoData]
    skipped: list[VideoImportSkipData]


def _to_data(video: Video) -> VideoData:
    """Map a video entity to its API representation."""
    return VideoData(
        id=video.id,
        project_id=video.project_id,
        filename=video.filename,
        width=video.width,
        height=video.height,
        fps=video.fps,
        duration_ms=video.duration_ms,
        video_codec=video.video_codec,
        audio_codec=video.audio_codec,
        checksum=video.checksum,
    )


def _skip_to_data(skip: video_commands.ImportSkip) -> VideoImportSkipData:
    """Map an import skip outcome to its API representation."""
    return VideoImportSkipData(path=skip.path, code=skip.code, message=skip.message)


def _project_not_found() -> HTTPException:
    """Build the structured 404 error for a missing project."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "PROJECT_NOT_FOUND",
            "message": "The requested project does not exist.",
            "recoverable": True,
        },
    )


def _video_not_found() -> HTTPException:
    """Build the structured 404 error for a missing video."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "VIDEO_NOT_FOUND",
            "message": "The requested video does not exist.",
            "recoverable": True,
        },
    )


@router.post(
    "/import",
    response_model=SuccessResponse[VideoImportResponseData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Import a batch of video files into a project",
)
def import_videos(
    payload: VideoImportRequest,
) -> SuccessResponse[VideoImportResponseData]:
    """Validate, probe, and persist a batch of paths (ADR-0009, partial success).

    Every path is reported individually: successfully imported files
    under ``imported`` and rejected ones (``INVALID_MEDIA`` or
    ``DUPLICATE_VIDEO``) under ``skipped``. An unknown ``project_id``
    fails the whole request with 404 ``PROJECT_NOT_FOUND`` before any
    path is touched.
    """
    try:
        result = video_commands.import_videos(payload.project_id, payload.paths)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(
        data=VideoImportResponseData(
            imported=[_to_data(video) for video in result.imported],
            skipped=[_skip_to_data(skip) for skip in result.skipped],
        )
    )


@router.get(
    "",
    response_model=SuccessResponse[list[VideoData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="List a project's videos",
)
def list_videos(
    project_id: Annotated[UUID, Query()],
) -> SuccessResponse[list[VideoData]]:
    """Return a project's videos ordered by creation time (ADR-0009)."""
    try:
        videos = video_queries.list_videos(project_id)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(data=[_to_data(video) for video in videos])


@router.get(
    "/{video_id}",
    response_model=SuccessResponse[VideoData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a video",
)
def get_video(video_id: UUID) -> SuccessResponse[VideoData]:
    """Return the video with the supplied identifier."""
    try:
        video = video_queries.get_video(video_id)
    except VideoNotFoundError as exc:
        raise _video_not_found() from exc
    return SuccessResponse(data=_to_data(video))


@router.delete(
    "/{video_id}",
    response_model=SuccessResponse[None],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Delete a video",
)
def delete_video(video_id: UUID) -> SuccessResponse[None]:
    """Delete the video and its dependent rows atomically."""
    try:
        video_commands.delete_video(video_id)
    except VideoNotFoundError as exc:
        raise _video_not_found() from exc
    return SuccessResponse(data=None)
