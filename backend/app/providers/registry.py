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
from backend.app.providers.diarization import DiarizationProvider
from backend.app.providers.faster_whisper_provider import FasterWhisperProvider
from backend.app.providers.mms_tts_provider import MmsTtsProvider
from backend.app.providers.ollama_translation_provider import (
    OllamaTranslationProvider,
)
from backend.app.providers.pyannote_diarization_provider import (
    PyannoteDiarizationProvider,
)
from backend.app.providers.speech import SpeechProvider
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.tts import TTSProvider


class ProviderCategory(StrEnum):
    """Provider category vocabulary (part 08); four categories so far.

    Later phases add more here.
    """

    SPEECH = "speech"
    DIARIZATION = "diarization"
    TRANSLATION = "translation"
    TTS = "tts"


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

    def get_diarization(self) -> DiarizationProvider:
        """Return the diarization provider as its category interface."""
        provider = self.get(ProviderCategory.DIARIZATION)
        if not isinstance(provider, DiarizationProvider):
            raise ProviderNotRegisteredError(ProviderCategory.DIARIZATION)
        return provider

    def get_translation(self) -> TranslationProvider:
        """Return the translation provider as its category interface."""
        provider = self.get(ProviderCategory.TRANSLATION)
        if not isinstance(provider, TranslationProvider):
            raise ProviderNotRegisteredError(ProviderCategory.TRANSLATION)
        return provider

    def get_tts(self) -> TTSProvider:
        """Return the TTS provider as its category interface."""
        provider = self.get(ProviderCategory.TTS)
        if not isinstance(provider, TTSProvider):
            raise ProviderNotRegisteredError(ProviderCategory.TTS)
        return provider


def default_provider_registry() -> ProviderRegistry:
    """Build the registry with the configured providers (ADR-0011/ADR-0012).

    Faster-Whisper is the only shipped speech provider; cloud speech
    providers are drop-ins once Phase 18 builds secure key storage.
    Pyannote is the only shipped diarization provider; it gracefully
    falls back to a single speaker when no Hugging Face token is
    configured (ADR-0012) rather than failing to construct. Ollama is the
    only shipped translation provider (ADR-0013); cloud translation
    providers (Gemini/OpenAI) are deferred to Phase 18 for the identical
    secure-key-storage reason as the other categories' cloud providers.
    MMS-TTS (``facebook/mms-tts-khm``) is the only shipped TTS provider
    (ADR-0015) — genuinely trained on Khmer, chosen over part 23's
    recommended XTTS after verifying XTTS does not officially support
    Khmer at all.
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
    registry.register(
        ProviderCategory.DIARIZATION,
        PyannoteDiarizationProvider(huggingface_token=settings.huggingface_token),
    )
    registry.register(
        ProviderCategory.TRANSLATION,
        OllamaTranslationProvider(
            host=settings.ollama_host,
            translation_model=settings.ollama_translation_model,
            refinement_model=settings.ollama_refinement_model,
        ),
    )
    registry.register(
        ProviderCategory.TTS,
        MmsTtsProvider(
            model_name=settings.mms_tts_model,
            device=settings.mms_tts_device,
        ),
    )
    return registry
