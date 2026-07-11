"""Provider metadata and health endpoints (part 20, Providers; ADR-0019).

``GET /providers`` reports the four registered providers' identity
only — metadata never triggers a model load. ``GET /providers/health``
and ``POST /providers/test`` run the providers' existing
``health_check()``s on demand (part 18: health checks never modify
provider state or force a load). The registry is resolved via FastAPI's
``Depends``, mirroring ``settings.py``'s ``Depends(get_settings)`` —
each request gets a freshly constructed registry (construction is
cheap; part 08), and tests substitute fakes via
``app.dependency_overrides``.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict

from backend.app.api.schemas import ErrorResponse, SuccessResponse
from backend.app.application.errors import ProviderNotFoundError
from backend.app.application.queries import provider as provider_queries
from backend.app.providers.base import ProviderStatus
from backend.app.providers.registry import (
    ProviderCategory,
    ProviderRegistry,
    default_provider_registry,
)

router = APIRouter(prefix="/providers", tags=["providers"])


class ProviderData(BaseModel):
    """Public identity of one registered provider (metadata only)."""

    id: str
    name: str
    category: ProviderCategory


class ProviderHealthData(BaseModel):
    """A provider's identity plus its self-reported health (ADR-0019)."""

    id: str
    name: str
    category: ProviderCategory
    status: ProviderStatus
    version: str
    model: str
    model_loaded: bool


class ProviderTestRequest(BaseModel):
    """Payload identifying which provider ``POST /providers/test`` checks."""

    model_config = ConfigDict(extra="forbid")

    provider_id: str


def _to_data(item: provider_queries.ProviderInfo) -> ProviderData:
    """Map a provider's identity to its API representation."""
    return ProviderData(id=item.id, name=item.name, category=item.category)


def _to_health_data(item: provider_queries.ProviderHealthInfo) -> ProviderHealthData:
    """Map a provider's identity + health to its API representation."""
    return ProviderHealthData(
        id=item.id,
        name=item.name,
        category=item.category,
        status=item.health.status,
        version=item.health.version,
        model=item.health.model,
        model_loaded=item.health.model_loaded,
    )


def _provider_not_found(exc: ProviderNotFoundError) -> HTTPException:
    """Build the structured 404 error for an unknown ``provider_id``."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "PROVIDER_NOT_FOUND",
            "message": f"No provider registered with id {exc.provider_id!r}.",
            "recoverable": True,
        },
    )


@router.get(
    "",
    response_model=SuccessResponse[list[ProviderData]],
    summary="List the four registered providers by category",
)
def list_providers(
    registry: Annotated[ProviderRegistry, Depends(default_provider_registry)],
) -> SuccessResponse[list[ProviderData]]:
    """Return id/name/category for every registered provider.

    Metadata only (ADR-0019) — never triggers a model load.
    """
    items = provider_queries.list_providers(registry)
    return SuccessResponse(data=[_to_data(item) for item in items])


@router.get(
    "/health",
    response_model=SuccessResponse[list[ProviderHealthData]],
    summary="Run a health check on every registered provider",
)
async def get_all_provider_health(
    registry: Annotated[ProviderRegistry, Depends(default_provider_registry)],
) -> SuccessResponse[list[ProviderHealthData]]:
    """Run ``health_check()`` on all four providers, on demand (ADR-0019)."""
    items = await provider_queries.check_all_health(registry)
    return SuccessResponse(data=[_to_health_data(item) for item in items])


@router.post(
    "/test",
    response_model=SuccessResponse[ProviderHealthData],
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
    summary="Run a health check on one provider by id",
)
async def test_provider(
    payload: ProviderTestRequest,
    registry: Annotated[ProviderRegistry, Depends(default_provider_registry)],
) -> SuccessResponse[ProviderHealthData]:
    """Run ``health_check()`` for the provider named by ``provider_id``."""
    try:
        item = await provider_queries.check_one_health(registry, payload.provider_id)
    except ProviderNotFoundError as exc:
        raise _provider_not_found(exc) from exc
    return SuccessResponse(data=_to_health_data(item))
