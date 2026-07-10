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
from backend.app.application.commands import export as export_commands
from backend.app.application.commands import video as video_commands
from backend.app.application.errors import (
    ExportDestinationError,
    ExportNotReadyError,
    ProjectNotFoundError,
    VideoNotFoundError,
)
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


class VideoExportRequest(BaseModel):
    """Payload for a user export (ADR-0018).

    ``artifacts`` selects from the seven ADR-0018 deliverables; an
    unknown name or an empty list fails Pydantic validation (422).
    ``subtitle_mode`` picks which of the export stage's mode-named
    subtitle files the ``srt``/``vtt`` artifacts copy.
    """

    model_config = ConfigDict(extra="forbid")

    destination_path: str
    artifacts: list[export_commands.ExportArtifact] = Field(min_length=1)
    subtitle_mode: export_commands.SubtitleMode = "khmer"


class ExportArtifactResultData(BaseModel):
    """One requested artifact's outcome (ADR-0009's per-item posture).

    ``overwritten`` documents the export's overwrite semantics per
    ADR-0018 Risks: an existing file of the same name in the destination
    is replaced, never silently — the flag reports that it happened.
    """

    artifact: str
    success: bool
    filename: str
    overwritten: bool
    reason: str | None


class VideoExportResponseData(BaseModel):
    """Per-artifact outcome of a user export, in request order."""

    artifacts: list[ExportArtifactResultData]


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


def _export_not_ready() -> HTTPException:
    """Build the structured 409 error for an unrendered video (ADR-0018).

    Recoverable, mirroring how the existing recoverable conflict
    (``QUEUE_BUSY``) maps: the resource exists but is not in a state the
    action needs yet — run the pipeline to completion and retry.
    """
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "EXPORT_NOT_READY",
            "message": "The video has no completed render to export yet.",
            "recoverable": True,
        },
    )


def _export_destination_invalid(exc: ExportDestinationError) -> HTTPException:
    """Build the structured 422 error for a rejected destination.

    A new part-20-extension code (no existing code covers a rejected
    output folder): the request was well-formed but its destination
    fails part 15's export-path validation — semantically the same
    class of failure Pydantic's 422 covers, with the validator's short
    generic reason (never the path itself) passed through.
    """
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "EXPORT_DESTINATION_INVALID",
            "message": f"The export destination was rejected: {exc.reason}.",
            "recoverable": True,
        },
    )


def _artifact_result_to_data(
    result: export_commands.ArtifactResult,
) -> ExportArtifactResultData:
    """Map one artifact outcome to its API representation."""
    return ExportArtifactResultData(
        artifact=result.artifact,
        success=result.success,
        filename=result.filename,
        overwritten=result.overwritten,
        reason=result.reason,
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


@router.post(
    "/{video_id}/export",
    response_model=SuccessResponse[VideoExportResponseData],
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_409_CONFLICT: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
    summary="Export a video's deliverables into a user-chosen folder",
)
def export_video(
    video_id: UUID, payload: VideoExportRequest
) -> SuccessResponse[VideoExportResponseData]:
    """Produce the requested artifacts on demand (ADR-0018).

    Request-level failures: 404 ``VIDEO_NOT_FOUND``, 409
    ``EXPORT_NOT_READY`` (no completed render yet), 422
    ``EXPORT_DESTINATION_INVALID`` (part 15 export-path validation).
    Everything past those preconditions reports PER ARTIFACT (ADR-0009's
    partial-success posture): each requested artifact comes back with
    its success flag, output filename, overwrite flag, and — on failure
    — a short reason. Exported files are never tracked as Asset rows.
    """
    try:
        result = export_commands.export_video(
            video_id,
            payload.destination_path,
            payload.artifacts,
            payload.subtitle_mode,
        )
    except VideoNotFoundError as exc:
        raise _video_not_found() from exc
    except ExportDestinationError as exc:
        raise _export_destination_invalid(exc) from exc
    except ExportNotReadyError as exc:
        raise _export_not_ready() from exc
    return SuccessResponse(
        data=VideoExportResponseData(
            artifacts=[
                _artifact_result_to_data(artifact) for artifact in result.artifacts
            ]
        )
    )
