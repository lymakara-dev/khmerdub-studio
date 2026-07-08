"""Translation provider contract (part 08; ADR-0013, ADR-0014).

Mirrors ``SpeechProvider``'s/``DiarizationProvider``'s shape, but with a
deliberate divergence in failure semantics: a translation failure is a
real, retryable stage failure (``TranslationUnavailableError``), never a
trigger for a graceful degrade the way ``DiarizationUnavailableError``
triggers ADR-0012's single-speaker fallback. Part 07 draws that
distinction explicitly — translation is the pipeline's core value
proposition, not an optional refinement.

ADR-0014 adds a second capability to this same category, not a new
category: ``refine``/``refine_batch`` are a second, distinct LLM pass
over text that has *already* been translated into Khmer — grammar and
terminology polish, not a second translation. Unlike a translation
failure, a refinement failure is handled by the caller (the stage
worker) as a graceful degrade to the unrefined text, per ADR-0014 —
this contract only defines what the method raises, not how a caller
reacts to it.
"""

from abc import abstractmethod
from collections.abc import Sequence

from backend.app.providers.base import BaseProvider


class TranslationProvider(BaseProvider):
    """The translation category contract (part 08; ADR-0013).

    Application code resolves this interface from the provider registry
    and never names a concrete class (part 08), so a future cloud
    provider (Gemini/OpenAI, deferred to Phase 18's secure key storage)
    is a drop-in later.
    """

    @abstractmethod
    async def translate(self, text: str) -> str:
        """Translate a single piece of text into Khmer.

        Raises
        :class:`~backend.app.providers.exceptions.TranslationUnavailableError`
        when the provider cannot produce a translation for any reason;
        never a raw engine exception.
        """

    @abstractmethod
    async def translate_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Translate every text in ``texts`` into Khmer, in order.

        Returns exactly ``len(texts)`` results, one per input, in the
        same order. Implementations should prefer one batched call for
        efficiency and fall back to translating each text individually
        (ADR-0013) when the batched response is unusable, before ever
        raising :class:`~backend.app.providers.exceptions.TranslationUnavailableError`.
        """

    @abstractmethod
    async def supported_languages(self) -> tuple[str, ...]:
        """Return the languages this provider can translate into.

        Returns a fixed ``("km",)`` for every provider shipped so far
        (ADR-0013): a general-purpose local LLM has no genuine
        language-capability-discovery mechanism the way a dedicated MT
        model would, so this is an honest fixed claim ("Khmer dubbing is
        this app's entire purpose"), not a real capability query.
        """

    @abstractmethod
    async def refine(self, text: str) -> str:
        """Refine a single piece of *already-translated* Khmer text.

        ``text`` is the output of a prior :meth:`translate`/
        :meth:`translate_batch` call, not source-language text. This is
        a second, distinct LLM pass (ADR-0014): grammar correction,
        consistent terminology, more natural phrasing/pronunciation, and
        preservation of brand names/proper nouns — not a second
        translation.

        Raises
        :class:`~backend.app.providers.exceptions.TranslationUnavailableError`
        when the provider cannot produce a refinement for any reason;
        never a raw engine exception. Unlike a translation failure, the
        caller (the stage worker) is expected to treat this as a
        recoverable, gracefully-degradable failure (ADR-0014), not a
        hard stage failure — but that policy lives with the caller, not
        this contract.
        """

    @abstractmethod
    async def refine_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Refine every *already-translated* Khmer text in ``texts``, in order.

        Returns exactly ``len(texts)`` results, one per input, in the
        same order. Implementations should prefer one batched call for
        efficiency and fall back to refining each text individually
        (mirroring ADR-0013's ``translate_batch`` recovery, reused here
        per ADR-0014) when the batched response is unusable, before ever
        raising :class:`~backend.app.providers.exceptions.TranslationUnavailableError`.
        """
