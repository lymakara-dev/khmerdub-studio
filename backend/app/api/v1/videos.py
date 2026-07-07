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
    job_id: UUID | None


class AssetData(BaseModel):
    """One of a video's generated assets, with content delivered uniformly.

    ``content_base64`` is the raw file bytes at the asset's storage path,
    base64-encoded, for every asset type including the waveform's JSON
    file (ADR-0010: one field, no per-type branching — the frontend
    decodes appropriately per ``asset_type``).
    """

    id: UUID
    asset_type: str
    content_base64: str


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
    """Map a video entity to its API representation.

    Looks up the video's linked job (ADR-0010: ``VideoData.job_id``) on
    every call — each caller already does one query for the video itself,
    and video lists in this app are per-project, not global, so the extra
    per-video lookup stays cheap at today's scale.
    """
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
        job_id=video_queries.get_linked_job_id(video.id),
    )


def _asset_to_data(asset: video_queries.AssetContent) -> AssetData:
    """Map an asset's resolved content to its API representation."""
    return AssetData(
        id=asset.id,
        asset_type=asset.asset_type,
        content_base64=asset.content_base64,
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


@router.get(
    "/{video_id}/assets",
    response_model=SuccessResponse[list[AssetData]],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a video's generated assets",
)
def get_video_assets(video_id: UUID) -> SuccessResponse[list[AssetData]]:
    """Return a video's generated assets with base64-encoded content.

    Returns an empty list (not an error) when the video exists but has no
    assets yet (ADR-0010).
    """
    try:
        assets = video_queries.list_asset_content(video_id)
    except VideoNotFoundError as exc:
        raise _video_not_found() from exc
    return SuccessResponse(data=[_asset_to_data(asset) for asset in assets])
