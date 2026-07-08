"""Provider-level exceptions (parts 08, 15, 18; ADR-0011).

The minimal subset of part 18's exception list that Phase 9 actually
needs; the cloud-oriented ones (``AuthenticationError``,
``RateLimitError``, ...) arrive with the Phase 18 providers that can
raise them.
"""


class ProviderError(Exception):
    """Base class for every failure raised by a provider.

    Carries only a short, generic ``reason`` — callers must never log the
    offending media path itself (part 15: never log full user paths).
    Mirrors ``MediaProbeError``'s convention exactly.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ModelUnavailableError(ProviderError):
    """Raised when a provider's model cannot be downloaded or loaded.

    The stage worker maps this to the retryable ``PROVIDER_UNAVAILABLE``
    error code (ADR-0011): the model may simply not be downloaded yet, or
    the machine may be transiently out of resources.
    """


class TranscriptionError(ProviderError):
    """Raised when transcription itself fails on the supplied audio.

    The stage worker maps this to the non-retryable ``INVALID_MEDIA``
    error code (ADR-0011): the model was loaded and running, so the
    failure lies with the input.
    """


class TranslationUnavailableError(ProviderError):
    """Raised when the translation provider cannot produce a result.

    Covers every failure mode uniformly (ADR-0013): Ollama unreachable,
    the configured model not pulled, and a malformed/size-mismatched
    response that even the per-segment fallback could not recover. This
    is the *only* exception ``OllamaTranslationProvider`` raises on
    failure, never a raw engine exception. Unlike
    ``DiarizationUnavailableError``, the WP-2 stage worker does **not**
    catch this to trigger a graceful degrade (ADR-0013's deliberate
    divergence from ADR-0012): it maps to the existing retryable
    ``PROVIDER_UNAVAILABLE`` code as a real, retryable stage failure —
    translation is the pipeline's core purpose, not an optional
    refinement.
    """


class DiarizationUnavailableError(ProviderError):
    """Raised when the diarization pipeline cannot be loaded or run.

    Covers every failure mode uniformly (ADR-0012): no Hugging Face
    token configured, an invalid token, an unaccepted model license, a
    network failure, or an incompatible environment — and, per
    ``PyannoteDiarizationProvider``'s own documented choice, inference
    failures too. This is the *only* exception
    ``PyannoteDiarizationProvider.detect_speakers``/``initialize`` raise
    on failure, never a raw engine exception (whose message could
    otherwise embed error text mentioning the token). The WP-2 stage
    worker catches this specific exception to trigger the graceful
    single-speaker fallback (``SPEAKER_00``) rather than failing the
    stage.
    """


class TtsUnavailableError(ProviderError):
    """Raised when the TTS provider's model cannot be loaded or run.

    Covers every failure mode uniformly (ADR-0015): tokenizer/model
    load failure and inference failure all surface as this one
    exception — mirroring ``TranslationUnavailableError``'s uniform
    shape. This is the *only* exception ``MmsTtsProvider.synthesize``/
    ``initialize`` raise on failure, never a raw engine exception. Like
    translation (and unlike diarization), the WP-2 stage worker does
    **not** catch this to trigger a graceful degrade (ADR-0015, matching
    ADR-0013's translation posture, not ADR-0012's diarization posture):
    a dub missing even one segment's audio is not usable, so this maps
    to the existing retryable ``PROVIDER_UNAVAILABLE`` code as a real
    stage failure.
    """
