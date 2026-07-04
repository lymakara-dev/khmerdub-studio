"""Backend health endpoint."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.infrastructure.database.session import get_database_session

LOGGER = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthData(BaseModel):
    """Health state for the backend and its required dependencies."""

    status: str
    database: str


@router.get(
    "/health",
    response_model=SuccessResponse[HealthData],
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Check backend health",
)
def health_check(
    session: Annotated[Session, Depends(get_database_session)],
) -> SuccessResponse[HealthData]:
    """Verify that the API is running and SQLite accepts queries."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        LOGGER.exception("Database health check failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "DATABASE_UNAVAILABLE",
                "message": "The application database is unavailable.",
                "recoverable": True,
            },
        ) from exc

    return SuccessResponse(data=HealthData(status="healthy", database="connected"))
