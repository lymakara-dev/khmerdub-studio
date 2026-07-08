"""SQLite implementation of the translation repository."""

from uuid import UUID

from sqlalchemy import delete, select

from backend.app.domain.entities.translation import (
    Translation,
    TtsOutput,
    VoiceAssignment,
)
from backend.app.domain.repositories.translation import TranslationRepository
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.repositories.base import SqliteRepository


def _to_domain(model: models.Translation) -> Translation:
    """Map a translation row to its domain entity."""
    return Translation(
        transcript_id=model.transcript_id,
        segment_id=model.segment_id,
        source_text=model.source_text,
        translated_text=model.translated_text,
        provider=model.provider,
        reviewed=model.reviewed,
        glossary_version=model.glossary_version,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _assignment_to_domain(model: models.VoiceAssignment) -> VoiceAssignment:
    """Map a voice-assignment row to its domain entity."""
    return VoiceAssignment(
        speaker_id=model.speaker_id,
        provider=model.provider,
        voice_name=model.voice_name,
        pitch=model.pitch,
        speed=model.speed,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _tts_output_to_domain(model: models.TtsOutput) -> TtsOutput:
    """Map a TTS-output row to its domain entity."""
    return TtsOutput(
        translation_id=model.translation_id,
        audio_path=model.audio_path,
        duration_ms=model.duration_ms,
        checksum=model.checksum,
        id=model.id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqliteTranslationRepository(SqliteRepository, TranslationRepository):
    """SQLite-backed persistence for the translation aggregate."""

    def save(self, translation: Translation) -> Translation:
        """Insert or update a translation and return the persisted state."""
        model = self._session.get(models.Translation, translation.id)
        if model is None:
            model = models.Translation(id=translation.id)
            self._session.add(model)
        model.transcript_id = translation.transcript_id
        model.segment_id = translation.segment_id
        model.source_text = translation.source_text
        model.translated_text = translation.translated_text
        model.provider = translation.provider
        model.reviewed = translation.reviewed
        model.glossary_version = translation.glossary_version
        self._session.flush()
        return _to_domain(model)

    def get(self, translation_id: UUID) -> Translation | None:
        """Return the translation with the given identifier, if present."""
        model = self._session.get(models.Translation, translation_id)
        return None if model is None else _to_domain(model)

    def list_for_transcript(self, transcript_id: UUID) -> list[Translation]:
        """Return a transcript's translations ordered by creation time."""
        statement = (
            select(models.Translation)
            .where(models.Translation.transcript_id == transcript_id)
            .order_by(models.Translation.created_at, models.Translation.id)
        )
        return [_to_domain(model) for model in self._session.scalars(statement)]

    def delete_for_transcript(self, transcript_id: UUID) -> None:
        """Bulk-delete every translation row for a transcript (ADR-0013).

        No RESTRICT-ordering dance is needed (unlike
        ``delete_speakers_for_transcript``): nothing yet references
        ``translations.id`` except ``tts_outputs``, which has no writer
        until Phase 13. A no-op when the transcript has no translations.
        """
        self._session.execute(
            delete(models.Translation).where(
                models.Translation.transcript_id == transcript_id
            )
        )
        self._session.flush()

    def delete_tts_outputs_for_transcript(self, transcript_id: UUID) -> None:
        """Bulk-delete every ``TtsOutput`` row belonging to a transcript.

        A join-based delete (mirroring ``deletion.py``'s
        ``delete_transcript_subtrees``): only ``TtsOutput`` rows whose
        ``translation_id`` belongs to one of the transcript's
        ``Translation`` rows are removed. The ``Translation`` rows
        themselves are left untouched (Phase 13 WP-2, ADR-0015) — a TTS
        re-run replaces synthesized audio, not the translations that
        produced it. A no-op when the transcript has no translations or
        no TTS outputs.
        """
        translation_ids = select(models.Translation.id).where(
            models.Translation.transcript_id == transcript_id
        )
        self._session.execute(
            delete(models.TtsOutput).where(
                models.TtsOutput.translation_id.in_(translation_ids)
            )
        )
        self._session.flush()

    def delete_tts_outputs_for_translation(self, translation_id: UUID) -> None:
        """Delete a single translation's ``TtsOutput`` rows, if any.

        Narrower than ``delete_tts_outputs_for_transcript``: only the
        given translation's audio is removed, not its transcript
        siblings'. A no-op when the translation has no TTS outputs.
        """
        self._session.execute(
            delete(models.TtsOutput).where(
                models.TtsOutput.translation_id == translation_id
            )
        )
        self._session.flush()

    def delete(self, translation_id: UUID) -> None:
        """Delete a translation and its TTS outputs in dependency order."""
        self._session.execute(
            delete(models.TtsOutput).where(
                models.TtsOutput.translation_id == translation_id
            )
        )
        self._session.execute(
            delete(models.Translation).where(models.Translation.id == translation_id)
        )
        self._session.flush()

    def save_voice_assignment(self, assignment: VoiceAssignment) -> VoiceAssignment:
        """Insert or update a voice assignment and return the persisted state."""
        model = self._session.get(models.VoiceAssignment, assignment.id)
        if model is None:
            model = models.VoiceAssignment(id=assignment.id)
            self._session.add(model)
        model.speaker_id = assignment.speaker_id
        model.provider = assignment.provider
        model.voice_name = assignment.voice_name
        model.pitch = assignment.pitch
        model.speed = assignment.speed
        self._session.flush()
        return _assignment_to_domain(model)

    def list_voice_assignments(self, speaker_id: UUID) -> list[VoiceAssignment]:
        """Return a speaker's voice assignments ordered by creation time."""
        statement = (
            select(models.VoiceAssignment)
            .where(models.VoiceAssignment.speaker_id == speaker_id)
            .order_by(
                models.VoiceAssignment.created_at, models.VoiceAssignment.id
            )
        )
        return [
            _assignment_to_domain(model) for model in self._session.scalars(statement)
        ]

    def save_tts_output(self, tts_output: TtsOutput) -> TtsOutput:
        """Insert or update a TTS output and return the persisted state."""
        model = self._session.get(models.TtsOutput, tts_output.id)
        if model is None:
            model = models.TtsOutput(id=tts_output.id)
            self._session.add(model)
        model.translation_id = tts_output.translation_id
        model.audio_path = tts_output.audio_path
        model.duration_ms = tts_output.duration_ms
        model.checksum = tts_output.checksum
        self._session.flush()
        return _tts_output_to_domain(model)

    def list_tts_outputs(self, translation_id: UUID) -> list[TtsOutput]:
        """Return a translation's TTS outputs ordered by creation time."""
        statement = (
            select(models.TtsOutput)
            .where(models.TtsOutput.translation_id == translation_id)
            .order_by(models.TtsOutput.created_at, models.TtsOutput.id)
        )
        return [
            _tts_output_to_domain(model) for model in self._session.scalars(statement)
        ]
