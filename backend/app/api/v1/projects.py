"""Project management endpoints (part 20, Projects)."""

from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.commands import project as project_commands
from backend.app.application.errors import ProjectNotFoundError
from backend.app.application.queries import project as project_queries
from backend.app.domain.entities.project import Project

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectData(BaseModel):
    """Public representation of a stored project."""

    id: UUID
    name: str
    root_path: str
    description: str | None
    thumbnail_path: str | None
    last_opened_at: datetime | None
    created_at: datetime | None
    updated_at: datetime | None


class ProjectThumbnailData(BaseModel):
    """A project's thumbnail content (ADR-0017, via ADR-0010's convention).

    ``content_base64`` is the raw thumbnail file bytes base64-encoded,
    mirroring ``GET /videos/{id}/assets``'s field shape. Both fields are
    null when the project has no thumbnail yet or its stored path is
    unreadable on disk — success, not an error.
    """

    content_base64: str | None
    mime_type: str | None


class ProjectCreateRequest(BaseModel):
    """Payload creating a new project (ADR-0007: name plus root directory)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    root_path: str
    description: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Reject blank project names."""
        if not value.strip():
            raise ValueError("name must not be blank")
        return value

    @field_validator("root_path")
    @classmethod
    def validate_root_path(cls, value: str) -> str:
        """Require a non-empty absolute filesystem path (part 15)."""
        if not value.strip() or not Path(value).is_absolute():
            raise ValueError("root_path must be a non-empty absolute path")
        return value


class ProjectUpdateRequest(BaseModel):
    """Partial project update.

    ``mark_opened`` is the ADR-0007 recency trigger: the server stamps
    ``last_opened_at`` with its own clock. Unknown fields — including any
    client-supplied timestamp — are rejected by validation.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    description: str | None = None
    mark_opened: bool = False

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        """Reject blank project names."""
        if value is not None and not value.strip():
            raise ValueError("name must not be blank")
        return value


def _to_data(project: Project) -> ProjectData:
    """Map a project entity to its API representation."""
    return ProjectData(
        id=project.id,
        name=project.name,
        root_path=project.root_path,
        description=project.description,
        thumbnail_path=project.thumbnail_path,
        last_opened_at=project.last_opened_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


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


@router.get(
    "",
    response_model=SuccessResponse[list[ProjectData]],
    summary="List projects ordered by recency",
)
def list_projects() -> SuccessResponse[list[ProjectData]]:
    """Return every project, most recently opened first (ADR-0007)."""
    projects = project_queries.list_projects()
    return SuccessResponse(data=[_to_data(project) for project in projects])


@router.post(
    "",
    response_model=SuccessResponse[ProjectData],
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
)
def create_project(payload: ProjectCreateRequest) -> SuccessResponse[ProjectData]:
    """Create a new project from a name and root directory."""
    project = project_commands.create_project(
        name=payload.name,
        root_path=payload.root_path,
        description=payload.description,
    )
    return SuccessResponse(data=_to_data(project))


@router.get(
    "/{project_id}",
    response_model=SuccessResponse[ProjectData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a project",
)
def get_project(project_id: UUID) -> SuccessResponse[ProjectData]:
    """Return the project with the supplied identifier."""
    try:
        project = project_queries.get_project(project_id)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(data=_to_data(project))


@router.get(
    "/{project_id}/thumbnail",
    response_model=SuccessResponse[ProjectThumbnailData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Get a project's thumbnail content",
)
def get_project_thumbnail(
    project_id: UUID,
) -> SuccessResponse[ProjectThumbnailData]:
    """Return the project's thumbnail base64-encoded (ADR-0017).

    Null content (success, not an error) when the project has no
    thumbnail yet or the stored path is unreadable on disk.
    """
    try:
        thumbnail = project_queries.get_project_thumbnail(project_id)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(
        data=ProjectThumbnailData(
            content_base64=thumbnail.content_base64,
            mime_type=thumbnail.mime_type,
        )
    )


@router.patch(
    "/{project_id}",
    response_model=SuccessResponse[ProjectData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Update a project",
)
def update_project(
    project_id: UUID, payload: ProjectUpdateRequest
) -> SuccessResponse[ProjectData]:
    """Update project fields and optionally set server-side recency."""
    updates = project_commands.ProjectUpdates(
        name=payload.name,
        description=payload.description,
        clear_description=(
            "description" in payload.model_fields_set
            and payload.description is None
        ),
        mark_opened=payload.mark_opened,
    )
    try:
        project = project_commands.update_project(project_id, updates)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(data=_to_data(project))


@router.delete(
    "/{project_id}",
    response_model=SuccessResponse[None],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Delete a project and its data",
)
def delete_project(project_id: UUID) -> SuccessResponse[None]:
    """Delete the project and every dependent row atomically."""
    try:
        project_commands.delete_project(project_id)
    except ProjectNotFoundError as exc:
        raise _project_not_found() from exc
    return SuccessResponse(data=None)
