"""Retry policy tests: error classification and max-retry eligibility."""

import pytest

from backend.app.application.queue.retry_policy import (
    ErrorClass,
    RetryPolicy,
    classify_error,
)


@pytest.mark.parametrize(
    "error_code",
    ["NETWORK_ERROR", "RATE_LIMITED", "TIMEOUT", "PROVIDER_UNAVAILABLE"],
)
def test_classify_error_marks_transient_failures_retryable(error_code: str) -> None:
    """Network, rate-limit, timeout, and provider-outage errors are retryable."""
    assert classify_error(error_code) is ErrorClass.RETRYABLE


@pytest.mark.parametrize(
    "error_code",
    [
        "INVALID_MEDIA",
        "CONFIGURATION_ERROR",
        "SOURCE_FILE_MISSING",
        "RENDER_FAILED",
        "EXPORT_FAILED",
    ],
)
def test_classify_error_marks_invalid_media_and_config_non_retryable(
    error_code: str,
) -> None:
    """Invalid media, configuration, missing-source, render, and export
    errors are never retried (part 10; ``RENDER_FAILED`` per ADR-0016 —
    the worker's in-encode NVENC fallback already absorbed the transient
    class; ``EXPORT_FAILED`` per ADR-0018 — deterministic text generation
    would only rebuild the same failing output)."""
    assert classify_error(error_code) is ErrorClass.NON_RETRYABLE


def test_classify_error_defaults_unknown_codes_to_non_retryable() -> None:
    """An unrecognized error code is treated as fatal, not retried."""
    assert classify_error("SOMETHING_UNEXPECTED") is ErrorClass.NON_RETRYABLE
    assert classify_error(None) is ErrorClass.NON_RETRYABLE


def test_retry_policy_allows_retries_up_to_the_configured_maximum() -> None:
    """A retryable error is eligible while retry_count is below the maximum."""
    policy = RetryPolicy(max_retries=2)

    first = policy.decide(retry_count=0, error_code="TIMEOUT")
    second = policy.decide(retry_count=1, error_code="TIMEOUT")
    third = policy.decide(retry_count=2, error_code="TIMEOUT")

    assert first.should_retry is True
    assert second.should_retry is True
    assert third.should_retry is False


def test_retry_policy_never_retries_non_retryable_errors() -> None:
    """A non-retryable error is never eligible, regardless of retry_count."""
    policy = RetryPolicy(max_retries=5)

    decision = policy.decide(retry_count=0, error_code="INVALID_MEDIA")

    assert decision.should_retry is False
    assert decision.error_class is ErrorClass.NON_RETRYABLE
