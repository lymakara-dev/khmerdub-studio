"""Translation provider contract (part 08; ADR-0013).

Mirrors ``SpeechProvider``'s/``DiarizationProvider``'s shape, but with a
deliberate divergence in failure semantics: a translation failure is a
real, retryable stage failure (``TranslationUnavailableError``), never a
trigger for a graceful degrade the way ``DiarizationUnavailableError``
triggers ADR-0012's single-speaker fallback. Part 07 draws that
distinction explicitly — translation is the pipeline's core value
proposition, not an optional refinement.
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
