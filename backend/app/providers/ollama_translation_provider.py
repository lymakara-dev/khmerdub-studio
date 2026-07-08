"""Local Ollama translation provider (parts 08, 23; ADR-0013).

Talks to Ollama's local HTTP API (``/api/generate``, structured JSON
output) directly via ``httpx`` rather than the official ``ollama`` PyPI
client (ADR-0013's Alternatives: ``httpx`` is already a vetted,
lockfile-present, fully-typed dependency; a single REST endpoint does
not justify a second HTTP-adjacent dependency, and hand-rolling the
request keeps full control over the structured-output prompt contract).

HTTP client choice: an ``httpx.AsyncClient`` constructed once per
provider instance, with an injectable ``transport`` (``httpx.MockTransport``
in tests — httpx's own first-class testing seam, per ADR-0013). This
codebase's stage workers already run inside the Phase 6 async scheduler's
event loop, so ``httpx.AsyncClient`` is used directly rather than a
synchronous ``httpx.Client`` bridged through ``asyncio.to_thread`` — that
bridge would be a redundant thread hop for what is already a native
async HTTP call.

Unlike ``FasterWhisperProvider``/``PyannoteDiarizationProvider``, there is
no client-side model to lazily load: Ollama loads and manages the model
entirely server-side. ``initialize()`` is therefore a true no-op here —
the HTTP client is constructed eagerly in ``__init__`` and is not itself
a "load" in the sense the other providers mean it.

Failure semantics (ADR-0013): a connection failure or a 404
(model-not-found) response raises :class:`TranslationUnavailableError`
immediately, with no fallback attempted — retrying a differently-shaped
prompt cannot fix an unreachable host or a missing model. A malformed or
size-mismatched *batch* response, by contrast, falls back to translating
each text individually before raising — a single stochastic malformed
response is exactly the kind of transient issue a simpler, one-item
prompt can plausibly recover from.
"""

import json
import logging
from collections.abc import Sequence

import httpx

from backend.app.providers.base import ProviderHealth, ProviderStatus
from backend.app.providers.exceptions import TranslationUnavailableError
from backend.app.providers.translation import TranslationProvider

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_SECONDS = 120.0
"""Local LLM inference over a batch of segments can be slow; generous
enough for a real translation call, short enough to fail a genuinely
hung request rather than block a stage worker forever."""

_SUPPORTED_LANGUAGES = ("km",)
"""Fixed claim, not a capability query (ADR-0013): see
``TranslationProvider.supported_languages``'s docstring."""

_PROMPT_GUIDELINES = (
    "You are a professional translator for a video dubbing studio, "
    "translating spoken dialogue into Khmer for a Cambodian audience. "
    "Preserve the original meaning; never translate word-for-word. Keep "
    "the translation natural and fluent, as a native Khmer speaker would "
    "say it aloud. Preserve jokes, emotion, and proper nouns. Respect "
    "Cambodian cultural context. Keep each translated line's length close "
    "to its original line's length, since the translation will be dubbed "
    "over timed audio. Avoid unnecessarily formal language unless the "
    "source line itself is formal."
)


def _batch_prompt(texts: Sequence[str]) -> str:
    """Build the batch prompt: one JSON array in, one JSON array out."""
    source_lines = json.dumps(list(texts), ensure_ascii=False)
    return (
        f"{_PROMPT_GUIDELINES}\n\n"
        "You will receive a JSON array of source lines, spoken in order. "
        "Translate each line independently into Khmer. Respond with ONLY "
        "a JSON array of strings, of exactly the same length and in the "
        "same order as the input, containing each line's Khmer "
        "translation. Do not add commentary, numbering, or any text "
        "outside the JSON array.\n\n"
        f"Input: {source_lines}"
    )


def _single_prompt(text: str) -> str:
    """Build the single-text prompt: one JSON object in, one JSON object out."""
    source_line = json.dumps(text, ensure_ascii=False)
    return (
        f"{_PROMPT_GUIDELINES}\n\n"
        "Translate the following line into Khmer. Respond with ONLY a "
        'JSON object of the exact shape {"translation": "<khmer text>"}. '
        "Do not add commentary or any text outside the JSON object.\n\n"
        f"Input: {source_line}"
    )


def _parse_batch_response(
    raw_response: str, *, expected: int
) -> tuple[str, ...] | None:
    """Parse a batch response, returning ``None`` when it is unusable.

    Unusable means: not valid JSON, not a JSON array, an array whose
    length does not match ``expected``, or an array containing a
    non-string element. Any of these triggers the per-segment fallback
    (ADR-0013) rather than an immediate failure.
    """
    try:
        parsed = json.loads(raw_response)
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, list) or len(parsed) != expected:
        return None
    if not all(isinstance(item, str) for item in parsed):
        return None
    return tuple(parsed)


def _parse_single_response(raw_response: str) -> str | None:
    """Parse a single-text response, returning ``None`` when it is unusable.

    Accepts either a bare JSON string or a JSON object shaped
    ``{"translation": "..."}`` — the model reliably produces one or the
    other under ``format: "json"``, so both are treated as valid.
    """
    try:
        parsed = json.loads(raw_response)
    except (TypeError, ValueError):
        return None
    if isinstance(parsed, str):
        return parsed
    if isinstance(parsed, dict):
        translation = parsed.get("translation")
        if isinstance(translation, str):
            return translation
    return None


class OllamaTranslationProvider(TranslationProvider):
    """Khmer translation via a local Ollama model (ADR-0013).

    See the module docstring for the HTTP client choice, prompt design,
    and failure-mapping rules.
    """

    id = "ollama"
    name = "Ollama"

    def __init__(
        self,
        host: str,
        model: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """Store configuration and construct the HTTP client.

        ``transport`` is the injectable testing seam (``httpx.MockTransport``
        in tests, ``None`` in production for a real network transport).
        """
        self._host = host
        self._model = model
        self._client = httpx.AsyncClient(
            base_url=host, transport=transport, timeout=timeout
        )

    async def initialize(self) -> None:
        """No-op (idempotent, part 18): nothing is loaded client-side.

        Ollama loads and manages the model entirely server-side; the
        HTTP client is already constructed in ``__init__``.
        """
        return None

    async def health_check(self) -> ProviderHealth:
        """Report reachability via a lightweight ``GET /api/tags``.

        Never triggers a translation and never modifies state (part 18).
        Reports :attr:`ProviderStatus.UNAVAILABLE` when the host cannot
        be reached or returns an unusable response, rather than raising —
        health checks report status, they do not fail.
        """
        try:
            response = await self._client.get("/api/tags")
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return ProviderHealth(
                status=ProviderStatus.UNAVAILABLE,
                version="unknown",
                model=self._model,
                model_loaded=False,
            )
        pulled_models = {
            entry.get("name")
            for entry in payload.get("models", [])
            if isinstance(entry, dict)
        }
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="unknown",
            model=self._model,
            model_loaded=self._model in pulled_models,
        )

    async def translate(self, text: str) -> str:
        """Translate one text via the single-text prompt (ADR-0013)."""
        return await self._translate_one(text)

    async def translate_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Batch-translate ``texts``, falling back to per-text calls.

        Sends every text in one prompt first. If the response fails to
        parse as a JSON array of the same length, falls back to
        translating each text individually (ADR-0013). A connection
        failure or missing-model response raised by the batched call
        itself propagates immediately with no fallback attempted (see
        module docstring).
        """
        if not texts:
            return ()

        raw_response = await self._generate(_batch_prompt(texts))
        parsed = _parse_batch_response(raw_response, expected=len(texts))
        if parsed is not None:
            return parsed

        LOGGER.warning(
            "Batch translation response malformed or size-mismatched; "
            "falling back to per-segment translation: count=%d",
            len(texts),
        )
        return tuple([await self._translate_one(text) for text in texts])

    async def supported_languages(self) -> tuple[str, ...]:
        """Return the fixed ``("km",)`` claim (ADR-0013)."""
        return _SUPPORTED_LANGUAGES

    async def shutdown(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def _translate_one(self, text: str) -> str:
        """Translate a single text, raising on any unusable response."""
        raw_response = await self._generate(_single_prompt(text))
        parsed = _parse_single_response(raw_response)
        if parsed is None:
            raise TranslationUnavailableError(
                "translation response could not be parsed"
            )
        return parsed

    async def _generate(self, prompt: str) -> str:
        """POST to ``/api/generate`` and return the model's raw text output.

        Raises :class:`TranslationUnavailableError` immediately (no
        fallback) on a connection failure or a 404 (model not found);
        any other non-200 status or a non-JSON envelope is also mapped to
        this exception, never a raw ``httpx`` exception.
        """
        try:
            response = await self._client.post(
                "/api/generate",
                json={
                    "model": self._model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                },
            )
        except httpx.HTTPError as error:
            raise TranslationUnavailableError(
                "Ollama host is unreachable"
            ) from error

        if response.status_code == 404:
            raise TranslationUnavailableError(
                f"translation model {self._model!r} is not available"
            )
        if response.status_code != httpx.codes.OK:
            raise TranslationUnavailableError(
                f"Ollama returned an unexpected status: {response.status_code}"
            )

        try:
            envelope = response.json()
        except ValueError as error:
            raise TranslationUnavailableError(
                "Ollama returned a non-JSON response envelope"
            ) from error

        raw_response = envelope.get("response") if isinstance(envelope, dict) else None
        if not isinstance(raw_response, str):
            raise TranslationUnavailableError(
                "Ollama response envelope is missing a 'response' field"
            )
        return raw_response
