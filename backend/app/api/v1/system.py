"""Backend system information endpoint."""

import platform
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.app.api.schemas import SuccessResponse
from backend.app.config import Settings, get_settings

router = APIRouter(tags=["system"])


class SystemData(BaseModel):
    """Runtime information describing the backend process."""

    name: str
    version: str
    environment: str
    python_version: str
    platform: str


@router.get(
    "/system",
    response_model=SuccessResponse[SystemData],
    summary="Report backend runtime information",
)
def system_info(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[SystemData]:
    """Return backend identity and runtime environment details."""
    data = SystemData(
        name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        python_version=platform.python_version(),
        platform=platform.platform(),
    )
    return SuccessResponse(data=data)
