"""Ollama translation provider tests against ``httpx.MockTransport``.

(ADR-0013, ADR-0014)

Every test injects a mock HTTP transport: no test ever makes a real
network call to Ollama (part 08: "Testability through mocks"). The real
local Ollama instance is exercised separately, outside pytest, as this
phase's live sanity check.
"""

import asyncio
import json
from collections.abc import Callable

import httpx
import pytest

from backend.app.providers import (
    OllamaTranslationProvider,
    ProviderStatus,
    TranslationUnavailableError,
)

_HOST = "http://ollama.test"
_MODEL = "qwen3:14b"
_REFINEMENT_MODEL = "qwen3:32b"


def _provider(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    refinement_model: str = _REFINEMENT_MODEL,
) -> OllamaTranslationProvider:
    """Build a provider whose HTTP client is bound to a mock transport.

    ``refinement_model`` defaults to a value distinct from ``_MODEL`` so
    tests can assert refinement calls use their own configured model,
    not the translation model (ADR-0014).
    """
    return OllamaTranslationProvider(
        host=_HOST,
        translation_model=_MODEL,
        refinement_model=refinement_model,
        transport=httpx.MockTransport(handler),
    )


def _generate_envelope(raw_response: str, *, status_code: int = 200) -> httpx.Response:
    """The Ollama ``/api/generate`` envelope shape: ``{"response": "..."}``."""
    return httpx.Response(status_code, json={"response": raw_response})


# --- translate_batch: success and fallback -----------------------------------


def test_translate_batch_success_parses_the_ordered_array() -> None:
    """A well-formed batch response parses in one round trip, in order."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _generate_envelope(json.dumps(["សួស្តី", "លាហើយ"]))

    provider = _provider(handler)

    result = asyncio.run(provider.translate_batch(["hello", "goodbye"]))

    assert result == ("សួស្តី", "លាហើយ")
    assert len(requests) == 1
    body = json.loads(requests[0].content)
    assert body["model"] == _MODEL
    assert body["format"] == "json"
    assert body["stream"] is False
    assert "hello" in body["prompt"]
    assert "goodbye" in body["prompt"]


def test_translate_batch_empty_sequence_returns_empty_without_a_call() -> None:
    """An empty input never reaches the network."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not be called for an empty batch")

    provider = _provider(handler)

    result = asyncio.run(provider.translate_batch([]))

    assert result == ()


def test_translate_batch_falls_back_to_per_segment_on_size_mismatch() -> None:
    """A batch array of the wrong length triggers the per-segment fallback."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # Malformed: only one element for a two-text batch.
            return _generate_envelope(json.dumps(["only-one"]))
        body = json.loads(request.content)
        translation = "សួស្តី" if "hello" in body["prompt"] else "លាហើយ"
        return _generate_envelope(json.dumps({"translation": translation}))

    provider = _provider(handler)

    result = asyncio.run(provider.translate_batch(["hello", "goodbye"]))

    assert result == ("សួស្តី", "លាហើយ")
    assert call_count == 3  # one batch attempt + two per-segment calls


def test_translate_batch_falls_back_to_per_segment_on_malformed_json() -> None:
    """A non-JSON batch response also triggers the per-segment fallback."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _generate_envelope("not valid json at all")
        return _generate_envelope(json.dumps({"translation": "សួស្តី"}))

    provider = _provider(handler)

    result = asyncio.run(provider.translate_batch(["hello"]))

    assert result == ("សួស្តី",)
    assert call_count == 2  # one batch attempt + one per-segment call


def test_translate_batch_raises_when_the_fallback_also_fails() -> None:
    """If the per-segment retry is also unusable, the provider raises."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope("still not valid json")

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.translate_batch(["hello", "goodbye"]))


# --- translate_batch/translate: no-fallback failure classes ------------------


def test_translate_batch_connection_failure_raises_without_fallback() -> None:
    """A connection failure raises immediately; no per-segment retry."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        raise httpx.ConnectError("connection refused", request=request)

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.translate_batch(["hello", "goodbye"]))

    assert call_count == 1


def test_translate_batch_missing_model_raises_without_fallback() -> None:
    """A 404 (model not pulled) raises immediately; no per-segment retry."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(404, json={"error": "model not found"})

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.translate_batch(["hello"]))

    assert call_count == 1


def test_translate_connection_failure_raises() -> None:
    """The single-text path maps a connection failure the same way."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.translate("hello"))


# --- translate: single-text success ------------------------------------------


def test_translate_single_text_accepts_a_json_object_response() -> None:
    """A ``{"translation": "..."}`` response is the documented object shape."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope(json.dumps({"translation": "សួស្តី"}))

    provider = _provider(handler)

    result = asyncio.run(provider.translate("hello"))

    assert result == "សួស្តី"


def test_translate_single_text_accepts_a_bare_json_string_response() -> None:
    """A bare JSON string response is also accepted (documented shape)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope(json.dumps("សួស្តី"))

    provider = _provider(handler)

    result = asyncio.run(provider.translate("hello"))

    assert result == "សួស្តី"


def test_translate_single_text_strips_a_leading_thinking_block() -> None:
    """A reasoning-capable model's <think> block prefix is stripped before
    parsing (Phase 25 QA fix) -- reproduced live: qwen3.5's `format: "json"`
    response still emitted <think>...</think> ahead of the JSON object,
    breaking a strict `json.loads` even though the model followed the
    documented object shape underneath it."""

    def handler(request: httpx.Request) -> httpx.Response:
        raw = '<think>weighing tone...</think>' + json.dumps(
            {"translation": "សួស្តី"}
        )
        return _generate_envelope(raw)

    provider = _provider(handler)

    result = asyncio.run(provider.translate("hello"))

    assert result == "សួស្តី"


def test_translate_batch_strips_a_leading_thinking_block() -> None:
    """The same <think> prefix is stripped on the batch path too."""

    def handler(request: httpx.Request) -> httpx.Response:
        raw = "<think>\nplanning the batch\n</think>\n" + json.dumps(
            ["សួស្តី", "លាហើយ"]
        )
        return _generate_envelope(raw)

    provider = _provider(handler)

    result = asyncio.run(provider.translate_batch(["hello", "goodbye"]))

    assert result == ("សួស្តី", "លាហើយ")


def test_translate_single_text_falls_back_to_thinking_when_response_is_empty() -> None:
    """Reproduced live against a real Ollama model (qwen3.5-ubuntu): under
    `format: "json"`, the model left `response` as an empty string and put
    its entire JSON answer in Ollama's separate `thinking` field instead --
    a distinct API-envelope-shape issue from the inline <think> tag case
    above, not text markup embedded inside `response`."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "response": "",
                "thinking": json.dumps({"translation": "សួស្តី"}),
            },
        )

    provider = _provider(handler)

    result = asyncio.run(provider.translate("hello"))

    assert result == "សួស្តី"


def test_translate_single_text_prefers_response_over_thinking() -> None:
    """A non-empty `response` is always used, even if `thinking` is also set."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "response": json.dumps({"translation": "សួស្តី"}),
                "thinking": json.dumps({"translation": "wrong"}),
            },
        )

    provider = _provider(handler)

    result = asyncio.run(provider.translate("hello"))

    assert result == "សួស្តី"


# --- refine_batch: success and fallback (ADR-0014) ----------------------------


def test_refine_batch_success_parses_the_ordered_array() -> None:
    """A well-formed batch response parses in one round trip, in order."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _generate_envelope(json.dumps(["សួស្តី​ ១", "លាហើយ ១"]))

    provider = _provider(handler)

    result = asyncio.run(
        provider.refine_batch(["សួស្តី", "លាហើយ"])
    )

    assert result == ("សួស្តី​ ១", "លាហើយ ១")
    assert len(requests) == 1
    body = json.loads(requests[0].content)
    assert body["model"] == _REFINEMENT_MODEL
    assert body["format"] == "json"
    assert body["stream"] is False
    assert "សួស្តី" in body["prompt"]
    assert "លាហើយ" in body["prompt"]


def test_refine_batch_empty_sequence_returns_empty_without_a_call() -> None:
    """An empty input never reaches the network."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not be called for an empty batch")

    provider = _provider(handler)

    result = asyncio.run(provider.refine_batch([]))

    assert result == ()


def test_refine_batch_falls_back_to_per_segment_on_size_mismatch() -> None:
    """A batch array of the wrong length triggers the per-segment fallback."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # Malformed: only one element for a two-text batch.
            return _generate_envelope(json.dumps(["only-one"]))
        body = json.loads(request.content)
        refined = "សួស្តី​ ១" if "សួស្តី" in body["prompt"] else "លាហើយ ១"
        return _generate_envelope(json.dumps({"translation": refined}))

    provider = _provider(handler)

    result = asyncio.run(provider.refine_batch(["សួស្តី", "លាហើយ"]))

    assert result == ("សួស្តី​ ១", "លាហើយ ១")
    assert call_count == 3  # one batch attempt + two per-segment calls


def test_refine_batch_falls_back_to_per_segment_on_malformed_json() -> None:
    """A non-JSON batch response also triggers the per-segment fallback."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return _generate_envelope("not valid json at all")
        return _generate_envelope(json.dumps({"translation": "សួស្តី​ ១"}))

    provider = _provider(handler)

    result = asyncio.run(provider.refine_batch(["សួស្តី"]))

    assert result == ("សួស្តី​ ១",)
    assert call_count == 2  # one batch attempt + one per-segment call


def test_refine_batch_raises_when_the_fallback_also_fails() -> None:
    """If the per-segment retry is also unusable, the provider raises."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope("still not valid json")

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.refine_batch(["សួស្តី", "លាហើយ"]))


def test_refine_batch_uses_the_configured_refinement_model() -> None:
    """Refinement requests use ``refinement_model``, distinct from translation's."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _generate_envelope(json.dumps(["សួស្តី​ ១"]))

    provider = _provider(handler, refinement_model="a-different-refinement-model")

    asyncio.run(provider.refine_batch(["សួស្តី"]))

    body = json.loads(requests[0].content)
    assert body["model"] == "a-different-refinement-model"
    assert body["model"] != _MODEL


# --- refine_batch/refine: no-fallback failure classes (ADR-0014) --------------


def test_refine_batch_connection_failure_raises_without_fallback() -> None:
    """A connection failure raises immediately; no per-segment retry."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        raise httpx.ConnectError("connection refused", request=request)

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.refine_batch(["សួស្តី", "លាហើយ"]))

    assert call_count == 1


def test_refine_batch_missing_model_raises_without_fallback() -> None:
    """A 404 (model not pulled) raises immediately; no per-segment retry."""
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(404, json={"error": "model not found"})

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.refine_batch(["សួស្តី"]))

    assert call_count == 1


def test_refine_connection_failure_raises() -> None:
    """The single-text path maps a connection failure the same way."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    provider = _provider(handler)

    with pytest.raises(TranslationUnavailableError):
        asyncio.run(provider.refine("សួស្តី"))


# --- refine: single-text success (ADR-0014) ------------------------------------


def test_refine_single_text_accepts_a_json_object_response() -> None:
    """A ``{"translation": "..."}`` response is the documented object shape."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope(json.dumps({"translation": "សួស្តី​ ១"}))

    provider = _provider(handler)

    result = asyncio.run(provider.refine("សួស្តី"))

    assert result == "សួស្តី​ ១"


def test_refine_single_text_accepts_a_bare_json_string_response() -> None:
    """A bare JSON string response is also accepted (documented shape)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _generate_envelope(json.dumps("សួស្តី​ ១"))

    provider = _provider(handler)

    result = asyncio.run(provider.refine("សួស្តី"))

    assert result == "សួស្តី​ ១"


def test_refine_single_text_uses_the_configured_refinement_model() -> None:
    """The single-text refinement path also uses ``refinement_model``."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return _generate_envelope(json.dumps({"translation": "សួស្តី​ ១"}))

    provider = _provider(handler, refinement_model="a-different-refinement-model")

    asyncio.run(provider.refine("សួស្តី"))

    body = json.loads(requests[0].content)
    assert body["model"] == "a-different-refinement-model"


# --- supported_languages ------------------------------------------------------


def test_supported_languages_returns_the_fixed_khmer_claim() -> None:
    """A fixed claim, not a capability query (ADR-0013)."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not be called")

    provider = _provider(handler)

    result = asyncio.run(provider.supported_languages())

    assert result == ("km",)


# --- health_check --------------------------------------------------------------


def test_health_check_reports_reachable_and_model_pulled() -> None:
    """A reachable host whose tags list includes the model reports OK."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": _MODEL}]})

    provider = _provider(handler)

    health = asyncio.run(provider.health_check())

    assert health.status is ProviderStatus.OK
    assert health.model == _MODEL
    assert health.model_loaded is True


def test_health_check_reports_model_not_pulled() -> None:
    """A reachable host missing the configured model reports not-loaded."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "llama3"}]})

    provider = _provider(handler)

    health = asyncio.run(provider.health_check())

    assert health.status is ProviderStatus.OK
    assert health.model_loaded is False


def test_health_check_reports_unavailable_when_unreachable() -> None:
    """A connection failure reports UNAVAILABLE rather than raising."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    provider = _provider(handler)

    health = asyncio.run(provider.health_check())

    assert health.status is ProviderStatus.UNAVAILABLE
    assert health.model_loaded is False


def test_health_check_never_triggers_a_translation_call() -> None:
    """Health checks never modify state or call ``/api/generate`` (part 18)."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": []})

    provider = _provider(handler)

    asyncio.run(provider.health_check())


# --- lifecycle / identity ------------------------------------------------------


def test_provider_identity() -> None:
    """The stable id/name feed the Phase 18 management UI."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not be called")

    provider = _provider(handler)

    assert provider.id == "ollama"
    assert provider.name == "Ollama"


def test_initialize_is_a_no_op() -> None:
    """No client-side model to load; repeated calls make no HTTP request."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("should not be called")

    provider = _provider(handler)

    asyncio.run(provider.initialize())
    asyncio.run(provider.initialize())


def test_shutdown_closes_the_http_client() -> None:
    """After shutdown, the underlying client refuses further requests."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    provider = _provider(handler)
    asyncio.run(provider.shutdown())

    with pytest.raises(RuntimeError):
        asyncio.run(provider.health_check())
