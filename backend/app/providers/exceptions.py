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
