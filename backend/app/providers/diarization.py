"""Diarization provider contract and typed results (part 08; ADR-0012).

Deliberately omits part 08's ``estimate_language()``: ADR-0011's
Faster-Whisper integration already detects language natively during
``speech_recognition`` and persists it on ``Transcript.language`` — a
redundant diarization-side implementation would be dead code, not
defensible completeness (ADR-0012).

The result carriers are shaped for the WP-2 stage worker (not built by
this package): ``DiarizationTurn`` feeds the segment-to-speaker
midpoint-assignment path, and ``GenderEstimate`` maps onto the Phase 4
``speakers`` table's ``estimated_gender``/``confidence`` columns.
"""

from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from backend.app.providers.base import BaseProvider


class Gender(StrEnum):
    """The closed gender-estimate vocabulary (part 07, Stage 8).

    ``speakers.estimated_gender`` (part 19) is a free string column, so
    a caller persists ``Gender.value`` directly; the enum exists here
    only to keep ``DiarizationProvider``'s contract closed and typed.
    """

    MALE = "male"
    FEMALE = "female"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class DiarizationTurn:
    """One continuous speech turn attributed to one speaker.

    ``speaker_label`` is the diarization engine's own turn identifier
    (e.g. Pyannote's ``SPEAKER_00``) — stable within one
    ``detect_speakers`` call, not a database id; the stage worker maps
    labels to persisted ``Speaker`` rows.
    """

    speaker_label: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True)
class GenderEstimate:
    """A provider's gender estimate for one speaker's voiced audio.

    ``confidence`` is ``None`` when the provider judges only the class
    (not a numeric confidence) is reliable enough to report, and always
    ``None`` when ``gender`` is ``Gender.UNKNOWN``.
    """

    gender: Gender
    confidence: float | None


class DiarizationProvider(BaseProvider):
    """The diarization category contract (part 08; ADR-0012).

    Application code resolves this interface from the provider registry
    and never names a concrete class (part 08), mirroring
    ``SpeechProvider``.
    """

    @abstractmethod
    async def detect_speakers(self, audio_path: Path) -> tuple[DiarizationTurn, ...]:
        """Return the ordered (by ``start_ms``) diarization turns for
        ``audio_path``.

        Raises
        :class:`~backend.app.providers.exceptions.DiarizationUnavailableError`
        when the diarization pipeline cannot be loaded or inference
        fails for any reason; never a raw engine exception. The WP-2
        stage worker catches this specific exception to trigger the
        graceful single-speaker fallback (ADR-0012) rather than failing
        the stage.
        """

    @abstractmethod
    async def estimate_gender(
        self,
        audio_path: Path,
        voiced_ranges: tuple[tuple[int, int], ...],
    ) -> GenderEstimate:
        """Estimate the gender of the speaker who owns ``voiced_ranges``.

        ``voiced_ranges`` is one speaker's collected ``(start_ms,
        end_ms)`` turns — from :meth:`detect_speakers` or from the
        single-speaker fallback's whole-transcript range — so the
        provider only ever needs time ranges to sample pitch from, not
        :class:`DiarizationTurn` or any notion of "which speaker this
        is" (ADR-0012: keeps the method reusable for the fallback path
        too, where there is no real diarization turn at all).

        Returns ``GenderEstimate(Gender.UNKNOWN, None)`` when too few
        voiced frames are found in ``voiced_ranges`` to estimate
        reliably (e.g. silence, or ranges too short). A gender-estimation
        failure is a per-speaker concern, never a stage-failing one
        (ADR-0012): callers should treat any exception raised here as
        that one speaker's estimate degrading to ``None``, not as
        grounds to fail the whole stage.
        """
