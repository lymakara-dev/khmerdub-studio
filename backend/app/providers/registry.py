"""Provider registry: resolves a category to its configured provider.

A plain in-code registry (ADR-0011: no manifests, no plugin discovery,
no hot-swap — Phases 18/21), mirroring the ``StageRegistry`` shape.
Application code requests the category interface from the registry,
never a concrete class (part 08), so widening the registry later does
not touch call sites.
"""

from enum import StrEnum

from backend.app.config import get_settings
from backend.app.providers.base import BaseProvider
from backend.app.providers.faster_whisper_provider import FasterWhisperProvider
from backend.app.providers.speech import SpeechProvider


class ProviderCategory(StrEnum):
    """Provider category vocabulary (part 08); one category so far.

    Later phases add ``TRANSLATION``, ``TTS``, ``DIARIZATION``, ... here.
    """

    SPEECH = "speech"


class ProviderNotRegisteredError(Exception):
    """Raised when a caller needs a provider category no one registered."""

    def __init__(self, category: ProviderCategory) -> None:
        super().__init__(
            f"No provider registered for category {category.value!r}"
        )
        self.category = category


class ProviderRegistry:
    """Looks up the configured provider for each category (part 08)."""

    def __init__(self) -> None:
        self._providers: dict[ProviderCategory, BaseProvider] = {}

    def register(
        self, category: ProviderCategory, provider: BaseProvider
    ) -> None:
        """Register (or replace) the provider for ``category``."""
        self._providers[category] = provider

    def get(self, category: ProviderCategory) -> BaseProvider:
        """Return the provider registered for ``category``."""
        try:
            return self._providers[category]
        except KeyError as error:
            raise ProviderNotRegisteredError(category) from error

    def get_speech(self) -> SpeechProvider:
        """Return the speech provider as its category interface."""
        provider = self.get(ProviderCategory.SPEECH)
        if not isinstance(provider, SpeechProvider):
            raise ProviderNotRegisteredError(ProviderCategory.SPEECH)
        return provider


def default_provider_registry() -> ProviderRegistry:
    """Build the registry with the configured providers (ADR-0011).

    Faster-Whisper is the only shipped provider; cloud speech providers
    are drop-ins once Phase 18 builds secure key storage.
    """
    settings = get_settings()
    registry = ProviderRegistry()
    registry.register(
        ProviderCategory.SPEECH,
        FasterWhisperProvider(
            model_name=settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        ),
    )
    return registry
