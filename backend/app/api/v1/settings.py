"""Settings endpoints (part 20, Settings; ADR-0019)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.commands import setting as setting_commands
from backend.app.application.errors import (
    InvalidSettingValueError,
    UnknownSettingKeyError,
)
from backend.app.application.queries import setting as setting_queries
from backend.app.config import Settings, get_settings

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingData(BaseModel):
    """Public representation of one whitelisted setting (ADR-0019).

    ``value`` is the effective value on the next launch; ``source``
    attributes it (pydantic default, stored database override, or
    explicit environment variable — environment always wins);
    ``requires_restart`` is true for every backend-consumed key, whose
    stored overrides apply once at startup.
    """

    key: str
    value: bool | int | str
    source: Literal["default", "database", "environment"]
    type: str
    requires_restart: bool


def _to_data(item: setting_queries.EffectiveSetting) -> SettingData:
    """Map an effective setting to its API representation."""
    return SettingData(
        key=item.key,
        value=item.value,
        source=item.source,
        type=item.type_name,
        requires_restart=item.requires_restart,
    )


def _unknown_setting_key(exc: UnknownSettingKeyError) -> HTTPException:
    """Build the structured 422 error for a non-whitelisted key.

    A part-20-extension code mirroring ``EXPORT_DESTINATION_INVALID``'s
    pattern: the request was well-formed JSON, but the key falls outside
    the ADR-0019 whitelist.
    """
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "UNKNOWN_SETTING_KEY",
            "message": f"Unknown setting key: {exc.key}.",
            "recoverable": True,
        },
    )


def _invalid_setting_value(exc: InvalidSettingValueError) -> HTTPException:
    """Build the structured 422 error for a type-invalid value.

    Echoes only the whitelisted key, never the rejected value.
    """
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "INVALID_SETTING_VALUE",
            "message": f"The value for setting '{exc.key}' is invalid.",
            "recoverable": True,
        },
    )


@router.get(
    "",
    response_model=SuccessResponse[list[SettingData]],
    summary="List every whitelisted setting with its effective value",
)
def list_settings(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[list[SettingData]]:
    """Return all whitelisted settings with value, source, and type."""
    effective = setting_queries.list_effective_settings(settings)
    return SuccessResponse(data=[_to_data(item) for item in effective])


@router.patch(
    "",
    response_model=SuccessResponse[list[SettingData]],
    responses={status.HTTP_422_UNPROCESSABLE_ENTITY: {"model": ErrorResponse}},
    summary="Update settings",
)
def update_settings(
    payload: dict[str, bool | int | str | None],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[list[SettingData]]:
    """Upsert a partial ``{key: value}`` map into the global scope.

    ``null`` deletes the stored row (reset to default/environment). The
    patch is atomic: an unknown key or type-invalid value rejects the
    whole request with 422 and stores nothing. Returns the refreshed
    effective settings; restart-flagged changes apply on the next launch.
    """
    try:
        setting_commands.update_settings(payload)
    except UnknownSettingKeyError as exc:
        raise _unknown_setting_key(exc) from exc
    except InvalidSettingValueError as exc:
        raise _invalid_setting_value(exc) from exc
    effective = setting_queries.list_effective_settings(settings)
    return SuccessResponse(data=[_to_data(item) for item in effective])
