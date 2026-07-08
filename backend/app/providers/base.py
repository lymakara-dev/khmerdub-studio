"""Common provider contract shared by every provider category (parts 08, 18).

This is the minimal core of part 18's ``BaseProvider`` sketch (ADR-0011:
no manifests, no discovery, no SDK versioning — Phases 18/21). Every
provider is an async engine: the stage workers that consume providers run
inside the Phase 6 async scheduler, so blocking work belongs behind
``asyncio.to_thread`` inside the implementation, never on the caller.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class ProviderStatus(StrEnum):
    """Health-check status vocabulary (part 18, Health Checks).

    ``UNAVAILABLE`` is added in Phase 11 (ADR-0013): every provider
    before ``OllamaTranslationProvider`` is a local, in-process engine
    whose health check only ever reports its own load state (never
    "down" independent of that) — ``OllamaTranslationProvider`` is the
    first genuinely networked provider, so its health check needs a
    status distinct from ``OK`` to report an unreachable host.
    """

    OK = "ok"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    """A provider's self-reported health (part 18: status, version, model).

    ``model_loaded`` reports whether the engine is warm; a health check
    must never force a load (part 18: "Health checks must not modify
    provider state").
    """

    status: ProviderStatus
    version: str
    model: str
    model_loaded: bool


class BaseProvider(ABC):
    """The lifecycle contract every provider implements (part 08).

    Concrete providers declare ``id`` (the stable string persisted to
    ``Transcript.provider`` and used for registry/configuration lookups)
    and ``name`` (the human-readable label the Phase 18 management UI will
    display).
    """

    id: str
    name: str

    @abstractmethod
    async def initialize(self) -> None:
        """Prepare the provider for work. Must be idempotent (part 18)."""

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        """Report health without modifying provider state (part 18)."""

    @abstractmethod
    async def shutdown(self) -> None:
        """Release the provider's resources. Safe to call when idle."""
