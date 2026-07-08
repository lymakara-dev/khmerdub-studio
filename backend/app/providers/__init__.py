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
)
from backend.app.providers.faster_whisper_provider import FasterWhisperProvider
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

__all__ = [
    "BaseProvider",
    "DiarizationProvider",
    "DiarizationTurn",
    "DiarizationUnavailableError",
    "FasterWhisperProvider",
    "Gender",
    "GenderEstimate",
    "ModelUnavailableError",
    "ProviderCategory",
    "ProviderError",
    "ProviderHealth",
    "ProviderNotRegisteredError",
    "ProviderRegistry",
    "ProviderStatus",
    "PyannoteDiarizationProvider",
    "SpeechProvider",
    "TranscriptionError",
    "TranscriptionResult",
    "TranscriptionSegment",
    "default_provider_registry",
]
