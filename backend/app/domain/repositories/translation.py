"""Translation repository interface."""

from abc import ABC, abstractmethod
from uuid import UUID

from backend.app.domain.entities.translation import (
    Translation,
    TtsOutput,
    VoiceAssignment,
)


class TranslationRepository(ABC):
    """Persistence boundary for the translation aggregate.

    Covers translations, speaker voice assignments, and generated TTS
    outputs (part 19 ERD: the translation branch of a transcript).
    """

    @abstractmethod
    def save(self, translation: Translation) -> Translation:
        """Insert or update a translation and return the persisted state."""

    @abstractmethod
    def get(self, translation_id: UUID) -> Translation | None:
        """Return the translation with the given identifier, if present."""

    @abstractmethod
    def list_for_transcript(self, transcript_id: UUID) -> list[Translation]:
        """Return a transcript's translations ordered by creation time."""

    @abstractmethod
    def delete_for_transcript(self, transcript_id: UUID) -> None:
        """Bulk-delete every translation row for a transcript.

        Used by the WP-2 stage worker's re-run-replace (ADR-0013): a
        simple delete-then-insert in one transaction, unlike Phase 10's
        RESTRICT-ordering dance for speakers — nothing yet references
        ``translations.id`` except ``tts_outputs``, which has no writer
        until Phase 13, so there is nothing to unlink first. A no-op
        when the transcript has no translations.
        """

    @abstractmethod
    def delete(self, translation_id: UUID) -> None:
        """Delete a translation and its TTS outputs in dependency order.

        The operation is a no-op when the translation does not exist.
        """

    @abstractmethod
    def save_voice_assignment(self, assignment: VoiceAssignment) -> VoiceAssignment:
        """Insert or update a voice assignment and return the persisted state."""

    @abstractmethod
    def list_voice_assignments(self, speaker_id: UUID) -> list[VoiceAssignment]:
        """Return a speaker's voice assignments ordered by creation time."""

    @abstractmethod
    def save_tts_output(self, tts_output: TtsOutput) -> TtsOutput:
        """Insert or update a TTS output and return the persisted state."""

    @abstractmethod
    def list_tts_outputs(self, translation_id: UUID) -> list[TtsOutput]:
        """Return a translation's TTS outputs ordered by creation time."""
