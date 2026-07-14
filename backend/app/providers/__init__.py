"""Provider abstraction layer (part 08; part 03 `providers/`; ADR-0011).

The parts 08/18 provider SDK: category interface contracts, typed
result models, provider exceptions, a plain in-code registry
(``ProviderRegistry``), and Phase 22's plugin layer (ADR-0022) —
filesystem-discovered manifests, SDK-version compatibility, and
explicit opt-in activation for third-party Speech/Translation/TTS
providers.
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
from backend.app.providers.plugin_loader import (
    DiscoveredPlugin,
    PluginConfigurationError,
    default_discover_plugins,
    parse_enabled_plugins,
    resolve_enabled_plugins,
    validate_plugin_configuration,
)
from backend.app.providers.plugin_manifest import (
    PLUGIN_SDK_VERSION,
    PluginManifest,
    PluginManifestError,
    is_sdk_compatible,
    parse_manifest,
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
    "DiscoveredPlugin",
    "FasterWhisperProvider",
    "Gender",
    "GenderEstimate",
    "MmsTtsProvider",
    "ModelUnavailableError",
    "OllamaTranslationProvider",
    "PLUGIN_SDK_VERSION",
    "PluginConfigurationError",
    "PluginManifest",
    "PluginManifestError",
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
    "default_discover_plugins",
    "default_provider_registry",
    "is_sdk_compatible",
    "parse_enabled_plugins",
    "parse_manifest",
    "resolve_enabled_plugins",
    "validate_plugin_configuration",
]
