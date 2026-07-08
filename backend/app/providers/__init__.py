"""Provider abstraction layer (part 08; part 03 `providers/`; ADR-0011).

The minimal core of the parts 08/18 provider SDK: category interface
contracts, typed result models, provider exceptions, and a plain in-code
registry. Manifests, plugin discovery, SDK versioning, hot-swap, and
capability filtering are deferred to Phases 18/21 (ADR-0011).
"""

from backend.app.providers.base import BaseProvider, ProviderHealth, ProviderStatus
from backend.app.providers.diarization import (
    DiarizationProvider,
    DiarizationTurn,
    Gender,
    GenderEstimate,
)
from backend.app.providers.exceptions import (
    DiarizationUnavailableError,
    ModelUnavailableError,
    ProviderError,
    TranscriptionError,
    TranslationUnavailableError,
    TtsUnavailableError,
)
from backend.app.providers.faster_whisper_provider import FasterWhisperProvider
from backend.app.providers.mms_tts_provider import MmsTtsProvider
from backend.app.providers.ollama_translation_provider import (
    OllamaTranslationProvider,
)
from backend.app.providers.pyannote_diarization_provider import (
    PyannoteDiarizationProvider,
)
from backend.app.providers.registry import (
    ProviderCategory,
    ProviderNotRegisteredError,
    ProviderRegistry,
    default_provider_registry,
)
from backend.app.providers.speech import (
    SpeechProvider,
    TranscriptionResult,
    TranscriptionSegment,
)
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.tts import SynthesizedAudio, TTSProvider

__all__ = [
    "BaseProvider",
    "DiarizationProvider",
    "DiarizationTurn",
    "DiarizationUnavailableError",
    "FasterWhisperProvider",
    "Gender",
    "GenderEstimate",
    "MmsTtsProvider",
    "ModelUnavailableError",
    "OllamaTranslationProvider",
    "ProviderCategory",
    "ProviderError",
    "ProviderHealth",
    "ProviderNotRegisteredError",
    "ProviderRegistry",
    "ProviderStatus",
    "PyannoteDiarizationProvider",
    "SpeechProvider",
    "SynthesizedAudio",
    "TTSProvider",
    "TranscriptionError",
    "TranscriptionResult",
    "TranscriptionSegment",
    "TranslationProvider",
    "TranslationUnavailableError",
    "TtsUnavailableError",
    "default_provider_registry",
]
