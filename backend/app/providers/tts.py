"""Text-to-speech provider contract and typed results (part 08; ADR-0015).

Mirrors ``SpeechProvider``'s/``DiarizationProvider``'s shape: a typed
result carrier plus one abstract async method. ``SynthesizedAudio``
carries already-converted 16-bit PCM samples (see its docstring for why)
so the WP-2 stage worker can hand them straight to
``backend.app.infrastructure.ffmpeg.wav_writer.write_wav`` without any
further conversion — the provider owns the float-to-int16 conversion
once, at the source, rather than have every consumer repeat it.
"""

from abc import abstractmethod
from dataclasses import dataclass

from backend.app.providers.base import BaseProvider


@dataclass(frozen=True, slots=True)
class SynthesizedAudio:
    """Raw synthesized audio for one segment of text (ADR-0015).

    ``samples`` is already-converted signed 16-bit PCM integers, ready
    to be packed by ``wav_writer.write_wav`` — chosen over a raw
    float/numpy representation so the WAV-writing helper's contract is
    a plain ``tuple[int, ...]`` with no engine-specific scaling
    knowledge, and so the result is trivially comparable/hashable in
    tests. ``sample_rate`` is 16000 Hz for ``facebook/mms-tts-khm``, but
    is carried per-result rather than assumed, since ``TTSProvider`` is
    a category interface a future engine may implement with a different
    native rate.
    """

    samples: tuple[int, ...]
    sample_rate: int


class TTSProvider(BaseProvider):
    """The text-to-speech category contract (part 08; ADR-0015).

    Application code resolves this interface from the provider registry
    and never names a concrete class (part 08), mirroring
    ``SpeechProvider``/``DiarizationProvider``.

    Deliberately has **no** ``synthesize_batch`` counterpart to
    ``TranslationProvider.translate_batch``: VITS-style inference
    operates on one text input per forward pass, with no meaningful
    batching benefit across the highly variable segment lengths this
    pipeline produces (ADR-0015). This is a considered omission, not an
    oversight — contrast with ``TranslationProvider``, whose single
    JSON-array LLM call genuinely benefits from batching.
    """

    @abstractmethod
    async def synthesize(self, text: str) -> SynthesizedAudio:
        """Synthesize speech audio for a single piece of Khmer text.

        ``text`` is expected to be a segment's *translated* Khmer text
        (``Translation.translated_text``, per ADR-0015) — this contract
        does not care about that provenance, only that it receives one
        string and returns one ``SynthesizedAudio``.

        Raises
        :class:`~backend.app.providers.exceptions.TtsUnavailableError`
        when the model cannot be loaded or inference fails for any
        reason; never a raw engine exception. The WP-2 stage worker
        does **not** catch this to trigger a graceful degrade (ADR-0015,
        matching ADR-0013's translation posture, not ADR-0012's
        diarization posture): it maps to the existing retryable
        ``PROVIDER_UNAVAILABLE`` code as a real, retryable stage
        failure.
        """
