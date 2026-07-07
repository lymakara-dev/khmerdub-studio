"""Speech-recognition provider contract and typed results (part 08; ADR-0011).

The result carriers are shaped to feed the Phase 4 transcript entities
directly: ``TranscriptionResult`` maps onto ``Transcript`` (``language``,
``confidence``, ``raw_json``) and each ``TranscriptionSegment`` onto a
``TranscriptSegment`` row (``start_ms``/``end_ms``/``text``/
``confidence``) — the WP-2 stage worker adds the ``sequence`` from tuple
order.
"""

from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path

from backend.app.providers.base import BaseProvider


@dataclass(frozen=True, slots=True)
class TranscriptionSegment:
    """A timestamped span of recognized speech.

    ``confidence`` is normalized to the 0..1 range (or ``None`` when the
    provider reports nothing usable); providers document their own
    mapping from engine-native scores.
    """

    start_ms: int
    end_ms: int
    text: str
    confidence: float | None


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    """Everything a speech provider produces for one audio file.

    ``raw_json`` is the provider's raw segment output serialized as JSON
    — persisted verbatim to ``Transcript.raw_json`` so later phases can
    reprocess it without re-running the model (ADR-0011).
    """

    language: str
    language_confidence: float | None
    segments: tuple[TranscriptionSegment, ...]
    raw_json: str


class SpeechProvider(BaseProvider):
    """The speech-recognition category contract (part 08).

    Application code resolves this interface from the provider registry
    and never names a concrete class (part 08), so cloud providers are
    drop-ins once Phase 18 builds key storage.
    """

    @abstractmethod
    async def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Transcribe the audio file at ``audio_path``.

        Raises :class:`~backend.app.providers.exceptions.ModelUnavailableError`
        when the model cannot be loaded and
        :class:`~backend.app.providers.exceptions.TranscriptionError` when
        transcription fails on the supplied audio; never a raw engine
        exception.
        """
