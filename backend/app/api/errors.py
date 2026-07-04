"""Application exception handling for the HTTP API.

Every handler renders the standard error envelope defined in the API
specification so clients receive a consistent, structured error shape.
"""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse, Response

from backend.app.api.schemas import ErrorDetail, ErrorResponse

LOGGER = logging.getLogger(__name__)


def _error_response(status_code: int, error: ErrorDetail) -> JSONResponse:
    """Render a structured error envelope with the given status code."""
    body = ErrorResponse(error=error)
    return JSONResponse(status_code=status_code, content=body.model_dump())


async def _handle_http_exception(_: Request, exc: Exception) -> Response:
    """Convert HTTP exceptions into the standard error envelope."""
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    detail: object = "An unexpected error occurred."
    if isinstance(exc, StarletteHTTPException):
        status_code = exc.status_code
        detail = exc.detail

    if isinstance(detail, dict) and "code" in detail:
        error = ErrorDetail(
            code=str(detail["code"]),
            message=str(detail.get("message", "")),
            recoverable=bool(detail.get("recoverable", False)),
        )
    else:
        error = ErrorDetail(
            code="HTTP_ERROR",
            message=str(detail),
            recoverable=False,
        )
    return _error_response(status_code, error)


async def _handle_validation_error(_: Request, exc: Exception) -> Response:
    """Convert request validation failures into the standard envelope."""
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        ErrorDetail(
            code="VALIDATION_ERROR",
            message="The request payload failed validation.",
            recoverable=True,
        ),
    )


async def _handle_unexpected_error(_: Request, exc: Exception) -> Response:
    """Convert unhandled exceptions into a safe, structured envelope."""
    LOGGER.exception("Unhandled application error")
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        ErrorDetail(
            code="INTERNAL_ERROR",
            message="An unexpected error occurred.",
            recoverable=False,
        ),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers that emit the standard structured error envelope."""
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
