"""Local Ollama translation provider (parts 08, 23; ADR-0013, ADR-0014).

Talks to Ollama's local HTTP API (``/api/generate``, structured JSON
output) directly via ``httpx`` rather than the official ``ollama`` PyPI
client (ADR-0013's Alternatives: ``httpx`` is already a vetted,
lockfile-present, fully-typed dependency; a single REST endpoint does
not justify a second HTTP-adjacent dependency, and hand-rolling the
request keeps full control over the structured-output prompt contract).

ADR-0014 extends this provider with a second capability: refinement.
``refine``/``refine_batch`` are a second, distinct LLM pass over text
that has *already* been translated into Khmer (grammar/terminology/
phrasing polish, not a second translation), using the same
``/api/generate`` endpoint and the same batch-then-per-segment-fallback
recovery as translation, but configured with an independently tunable
model (``refinement_model``, distinct from ``translation_model`` even
though both default to ``qwen3:14b`` today).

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
(or refining) each text individually before raising — a single
stochastic malformed response is exactly the kind of transient issue a
simpler, one-item prompt can plausibly recover from. Note that this
exception's *meaning to the caller* differs between the two operations
(ADR-0014): a translation failure is a hard stage failure, a refinement
failure is a gracefully-degraded one — but that policy lives in the
stage worker, not here; this provider raises the same exception type
for both and lets the caller decide.
"""

import json
import logging
import re
from collections.abc import Callable, Sequence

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


_REFINEMENT_GUIDELINES = (
    "You are a professional Khmer language editor for a video dubbing "
    "studio. You will receive Khmer text that has already been "
    "translated from English dialogue by a machine translator — it is "
    "NOT source text to translate, it is already Khmer. Improve it: "
    "correct any grammar mistakes, normalize terminology and keep it "
    "consistent across the batch (the same source term should read the "
    "same way in Khmer every time it recurs), and improve natural "
    "phrasing and pronunciation as a native Khmer speaker would read it "
    "aloud. Preserve brand names and proper nouns exactly as written; do "
    "not translate or alter them. Do not change the meaning, and do not "
    "add or remove content — only polish the existing Khmer text."
)


def _refine_batch_prompt(texts: Sequence[str]) -> str:
    """Build the refinement batch prompt: one JSON array in, one out."""
    khmer_lines = json.dumps(list(texts), ensure_ascii=False)
    return (
        f"{_REFINEMENT_GUIDELINES}\n\n"
        "You will receive a JSON array of already-translated Khmer "
        "lines, spoken in order. Refine each line independently. "
        "Respond with ONLY a JSON array of strings, of exactly the same "
        "length and in the same order as the input, containing each "
        "line's refined Khmer text. Do not add commentary, numbering, or "
        "any text outside the JSON array.\n\n"
        f"Input: {khmer_lines}"
    )


def _refine_single_prompt(text: str) -> str:
    """Build the refinement single-text prompt: one JSON object in/out."""
    khmer_line = json.dumps(text, ensure_ascii=False)
    return (
        f"{_REFINEMENT_GUIDELINES}\n\n"
        "Refine the following already-translated Khmer line. Respond "
        'with ONLY a JSON object of the exact shape {"translation": '
        '"<refined khmer text>"}. Do not add commentary or any text '
        "outside the JSON object.\n\n"
        f"Input: {khmer_line}"
    )


_THINKING_BLOCK_RE = re.compile(r"\A\s*<think>.*?</think>\s*", re.DOTALL)


def _strip_leading_thinking_block(raw_response: str) -> str:
    """Strip a leading ``<think>...</think>`` block, if present.

    Reproduced live (Phase 25 QA fix): a reasoning-capable model (e.g.
    Qwen's "thinking" variants, DeepSeek-R1) can still prefix its
    ``format: "json"`` response with a ``<think>`` block before the
    actual JSON payload — Ollama's ``format: "json"`` constraint does
    not guarantee the *entire* response is JSON for every model
    template, only that valid JSON appears somewhere in it. A bare
    ``json.loads`` on the raw response then fails even though the model
    followed the documented shape underneath the reasoning block.
    """
    return _THINKING_BLOCK_RE.sub("", raw_response, count=1)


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
        parsed = json.loads(_strip_leading_thinking_block(raw_response))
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
        parsed = json.loads(_strip_leading_thinking_block(raw_response))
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
    """Khmer translation and refinement via local Ollama models (ADR-0013, ADR-0014).

    See the module docstring for the HTTP client choice, prompt design,
    and failure-mapping rules.
    """

    id = "ollama"
    name = "Ollama"

    def __init__(
        self,
        host: str,
        translation_model: str,
        refinement_model: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        """Store configuration and construct the HTTP client.

        ``translation_model`` and ``refinement_model`` are independently
        configurable (ADR-0014) even though they share one default
        (``qwen3:14b``) today. ``transport`` is the injectable testing
        seam (``httpx.MockTransport`` in tests, ``None`` in production
        for a real network transport).
        """
        self._host = host
        self._translation_model = translation_model
        self._refinement_model = refinement_model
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
                model=self._translation_model,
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
            model=self._translation_model,
            model_loaded=self._translation_model in pulled_models,
        )

    async def translate(self, text: str) -> str:
        """Translate one text via the single-text prompt (ADR-0013)."""
        return await self._single_with_fallback(
            text,
            model=self._translation_model,
            single_prompt=_single_prompt,
            operation="translation",
        )

    async def translate_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Batch-translate ``texts``, falling back to per-text calls.

        Sends every text in one prompt first. If the response fails to
        parse as a JSON array of the same length, falls back to
        translating each text individually (ADR-0013). A connection
        failure or missing-model response raised by the batched call
        itself propagates immediately with no fallback attempted (see
        module docstring).
        """
        return await self._batch_with_fallback(
            texts,
            model=self._translation_model,
            batch_prompt=_batch_prompt,
            single_prompt=_single_prompt,
            operation="translation",
        )

    async def refine(self, text: str) -> str:
        """Refine one already-translated Khmer text (ADR-0014)."""
        return await self._single_with_fallback(
            text,
            model=self._refinement_model,
            single_prompt=_refine_single_prompt,
            operation="refinement",
        )

    async def refine_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Batch-refine ``texts``, falling back to per-text calls.

        Identical recovery strategy to :meth:`translate_batch` (ADR-0013,
        reused for refinement per ADR-0014): sends every already-Khmer
        text in one prompt first, and falls back to refining each text
        individually if the batched response is unusable. A connection
        failure or missing-model response raised by the batched call
        itself propagates immediately with no fallback attempted.
        """
        return await self._batch_with_fallback(
            texts,
            model=self._refinement_model,
            batch_prompt=_refine_batch_prompt,
            single_prompt=_refine_single_prompt,
            operation="refinement",
        )

    async def supported_languages(self) -> tuple[str, ...]:
        """Return the fixed ``("km",)`` claim (ADR-0013)."""
        return _SUPPORTED_LANGUAGES

    async def shutdown(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    async def _batch_with_fallback(
        self,
        texts: Sequence[str],
        *,
        model: str,
        batch_prompt: Callable[[Sequence[str]], str],
        single_prompt: Callable[[str], str],
        operation: str,
    ) -> tuple[str, ...]:
        """Shared batch-then-per-segment-fallback control flow.

        Used by both ``translate_batch`` (ADR-0013) and ``refine_batch``
        (ADR-0014) — the two operations differ only in which model and
        prompt-builder functions they use; the recovery flow itself is
        identical, so it lives here once rather than being duplicated.
        """
        if not texts:
            return ()

        raw_response = await self._generate(model, batch_prompt(texts))
        parsed = _parse_batch_response(raw_response, expected=len(texts))
        if parsed is not None:
            return parsed

        LOGGER.warning(
            "Batch %s response malformed or size-mismatched; falling "
            "back to per-segment %s: count=%d",
            operation,
            operation,
            len(texts),
        )
        return tuple(
            [
                await self._single_with_fallback(
                    text, model=model, single_prompt=single_prompt, operation=operation
                )
                for text in texts
            ]
        )

    async def _single_with_fallback(
        self,
        text: str,
        *,
        model: str,
        single_prompt: Callable[[str], str],
        operation: str,
    ) -> str:
        """Perform a single-text call, raising on any unusable response.

        Shared by ``translate``/``refine`` and by the per-segment
        fallback branch of ``_batch_with_fallback``.
        """
        raw_response = await self._generate(model, single_prompt(text))
        parsed = _parse_single_response(raw_response)
        if parsed is None:
            raise TranslationUnavailableError(
                f"{operation} response could not be parsed"
            )
        return parsed

    async def _generate(self, model: str, prompt: str) -> str:
        """POST to ``/api/generate`` and return the model's raw text output.

        ``model`` is passed explicitly (rather than read from an
        instance attribute) since translation and refinement now use
        independently configurable models (ADR-0014). Raises
        :class:`TranslationUnavailableError` immediately (no fallback) on
        a connection failure or a 404 (model not found); any other
        non-200 status or a non-JSON envelope is also mapped to this
        exception, never a raw ``httpx`` exception.
        """
        try:
            response = await self._client.post(
                "/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "format": "json",
                    "stream": False,
                    # Reproduced live: a reasoning-capable model can still
                    # route its entire structured-JSON answer through
                    # Ollama's separate `thinking` field (leaving `response`
                    # empty) even under format:"json" -- this call needs a
                    # deterministic, parseable answer, not a reasoning
                    # trace. Older Ollama versions that don't recognize
                    # `think` simply ignore the unknown field.
                    "think": False,
                },
            )
        except httpx.HTTPError as error:
            raise TranslationUnavailableError(
                "Ollama host is unreachable"
            ) from error

        if response.status_code == 404:
            raise TranslationUnavailableError(
                f"model {model!r} is not available"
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
        if raw_response == "":
            # Reproduced live against a real model (qwen3.5-ubuntu): under
            # format:"json", some reasoning-capable model templates leave
            # `response` empty and put the entire JSON answer in Ollama's
            # separate `thinking` field instead -- a distinct envelope-shape
            # issue from an inline <think> tag embedded within `response`
            # (see _strip_leading_thinking_block), which this doesn't
            # overlap with since it only applies when `response` itself has
            # nothing to strip from.
            thinking = envelope.get("thinking") if isinstance(envelope, dict) else None
            if isinstance(thinking, str) and thinking != "":
                return thinking
        return raw_response
