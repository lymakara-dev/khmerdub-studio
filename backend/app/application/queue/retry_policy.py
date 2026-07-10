"""Retry policy: error classification and eligibility (part 10, Retry Policy)."""

from dataclasses import dataclass
from enum import StrEnum


class ErrorClass(StrEnum):
    """Whether a stage failure is worth retrying automatically."""

    RETRYABLE = "retryable"
    NON_RETRYABLE = "non_retryable"


# Part 10: retry temporary network failures, provider rate limits, and
# timeouts; never retry invalid media or configuration errors. Part 20's
# error-code registry supplies the concrete codes used here.
# RENDER_FAILED is explicitly non-retryable (ADR-0016): the worker's
# in-encode NVENC→libx264 fallback already absorbs the transient GPU
# class, so what remains is deterministic and would loop uselessly.
# EXPORT_FAILED is likewise non-retryable (ADR-0018): subtitle
# generation is deterministic text generation — a retry would only
# rebuild the same failing output.
_RETRYABLE_ERROR_CODES: frozenset[str] = frozenset(
    {"NETWORK_ERROR", "RATE_LIMITED", "TIMEOUT", "PROVIDER_UNAVAILABLE"}
)
_NON_RETRYABLE_ERROR_CODES: frozenset[str] = frozenset(
    {
        "INVALID_MEDIA",
        "CONFIGURATION_ERROR",
        "SOURCE_FILE_MISSING",
        "RENDER_FAILED",
        "EXPORT_FAILED",
    }
)


def classify_error(error_code: str | None) -> ErrorClass:
    """Classify a stage failure as retryable or not.

    An unrecognized (or missing) error code classifies as non-retryable:
    treating an unclassified failure as fatal is safer than risking a
    retry loop on a permanent error part 10 never anticipated (judgment
    call — reported to the lead).
    """
    if error_code in _RETRYABLE_ERROR_CODES:
        return ErrorClass.RETRYABLE
    return ErrorClass.NON_RETRYABLE


@dataclass(frozen=True, slots=True)
class RetryDecision:
    """The classification of a failure and whether to auto-retry it."""

    error_class: ErrorClass
    should_retry: bool


class RetryPolicy:
    """Applies a configurable maximum to automatic retry eligibility."""

    def __init__(self, max_retries: int) -> None:
        self._max_retries = max_retries

    def decide(self, retry_count: int, error_code: str | None) -> RetryDecision:
        """Decide whether a failed job should be requeued automatically.

        ``retry_count`` is the count *before* this failure; the caller
        increments it only when ``should_retry`` is true, so
        ``max_retries`` is the number of automatic retries allowed (not
        counting the original attempt).
        """
        error_class = classify_error(error_code)
        should_retry = (
            error_class is ErrorClass.RETRYABLE and retry_count < self._max_retries
        )
        return RetryDecision(error_class=error_class, should_retry=should_retry)
