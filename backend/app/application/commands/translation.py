"""Translation write use cases (Phase 14 review workflow).

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the translation repository inside it, so route handlers
never touch repositories or sessions (part 05, Application Layer).
"""

import logging
from dataclasses import dataclass, replace
from uuid import UUID

from backend.app.application.errors import TranslationNotFoundError
from backend.app.domain.entities.translation import Translation
from backend.app.infrastructure.database.repositories import (
    SqliteTranslationRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TranslationUpdates:
    """Requested field changes for an existing translation.

    Both fields are independently optional; ``None`` means "leave
    untouched" for each — unlike ``ProjectUpdates.description``,
    ``translated_text`` is never nullable, so there is no
    clear-vs-untouched ambiguity to resolve here.
    """

    translated_text: str | None = None
    reviewed: bool | None = None


def _apply_updates(
    translation: Translation, updates: TranslationUpdates
) -> Translation:
    """Return a copy of the translation with the requested changes applied."""
    return replace(
        translation,
        translated_text=(
            updates.translated_text
            if updates.translated_text is not None
            else translation.translated_text
        ),
        reviewed=(
            updates.reviewed if updates.reviewed is not None else translation.reviewed
        ),
    )


def update_translation(
    translation_id: UUID, updates: TranslationUpdates
) -> Translation:
    """Apply field updates to a stored translation.

    When ``translated_text`` changes, the translation's existing
    ``TtsOutput`` (if any) is deleted in the same transaction — edited
    text invalidates previously synthesized audio (Phase 14 design's
    "stale TTS handling" decision). Re-synthesizing is a ``tts`` queue
    stage re-run, not this use case's concern. Raises
    :class:`TranslationNotFoundError` if ``translation_id`` does not
    reference an existing translation.
    """
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        existing = repository.get(translation_id)
        if existing is None:
            raise TranslationNotFoundError(translation_id)
        updated = repository.save(_apply_updates(existing, updates))
        if updates.translated_text is not None:
            repository.delete_tts_outputs_for_translation(translation_id)
    LOGGER.info("Translation updated: %s", translation_id)
    return updated
