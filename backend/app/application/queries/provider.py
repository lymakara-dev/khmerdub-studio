"""Provider read queries (part 20, Providers; ADR-0019).

Metadata (id/name/category) never triggers a model load — a provider's
``id``/``name`` are class attributes, readable without calling
``initialize()``/``health_check()`` (part 08: registry construction
alone never loads a model). Health checks run only on demand, here,
via each provider's own ``health_check()`` (part 18: "Health checks
must not modify provider state").
"""

from dataclasses import dataclass

from backend.app.application.errors import ProviderNotFoundError
from backend.app.providers.base import BaseProvider, ProviderHealth
from backend.app.providers.registry import ProviderCategory, ProviderRegistry

_CATEGORIES: tuple[ProviderCategory, ...] = (
    ProviderCategory.SPEECH,
    ProviderCategory.DIARIZATION,
    ProviderCategory.TRANSLATION,
    ProviderCategory.TTS,
)


@dataclass(frozen=True, slots=True)
class ProviderInfo:
    """One registered provider's identity — metadata only, no health."""

    id: str
    name: str
    category: ProviderCategory


@dataclass(frozen=True, slots=True)
class ProviderHealthInfo:
    """One registered provider's identity plus its self-reported health."""

    id: str
    name: str
    category: ProviderCategory
    health: ProviderHealth


def list_providers(registry: ProviderRegistry) -> list[ProviderInfo]:
    """Return id/name/category for the four registered providers.

    Reads only each provider's ``id``/``name`` class attributes — never
    calls ``initialize()`` or ``health_check()`` (``GET /providers`` must
    never trigger a model load, ADR-0019).
    """
    return [_to_info(category, registry.get(category)) for category in _CATEGORIES]


async def check_all_health(registry: ProviderRegistry) -> list[ProviderHealthInfo]:
    """Run ``health_check()`` on every registered provider, on demand."""
    return [
        await _check_one(category, registry.get(category)) for category in _CATEGORIES
    ]


async def check_one_health(
    registry: ProviderRegistry, provider_id: str
) -> ProviderHealthInfo:
    """Run ``health_check()`` for the provider matching ``provider_id``.

    Raises :class:`ProviderNotFoundError` when no registered provider's
    ``id`` matches.
    """
    for category in _CATEGORIES:
        provider = registry.get(category)
        if provider.id == provider_id:
            return await _check_one(category, provider)
    raise ProviderNotFoundError(provider_id)


def _to_info(category: ProviderCategory, provider: BaseProvider) -> ProviderInfo:
    """Map a constructed provider to its public identity."""
    return ProviderInfo(id=provider.id, name=provider.name, category=category)


async def _check_one(
    category: ProviderCategory, provider: BaseProvider
) -> ProviderHealthInfo:
    """Run one provider's health check and pair it with its identity."""
    health = await provider.health_check()
    return ProviderHealthInfo(
        id=provider.id, name=provider.name, category=category, health=health
    )
