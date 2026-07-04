"""Shared API response contracts."""

from pydantic import BaseModel, Field


class SuccessResponse[ResponseData](BaseModel):
    """Standard successful API response."""

    success: bool = True
    data: ResponseData
    meta: dict[str, object] = Field(default_factory=dict)


class ErrorDetail(BaseModel):
    """Public, actionable API error detail."""

    code: str
    message: str
    recoverable: bool


class ErrorResponse(BaseModel):
    """Standard failed API response."""

    success: bool = False
    error: ErrorDetail
