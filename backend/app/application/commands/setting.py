"""Settings write use cases (ADR-0019).

Use cases own the unit of work: each one opens a ``session_scope`` and
orchestrates the settings repository inside it, so route handlers never
touch repositories or sessions (part 05, Application Layer). This is the
first writer of the Phase 4 ``settings`` table.
"""

import logging
from collections.abc import Mapping

from pydantic import ValidationError

from backend.app.application.errors import (
    InvalidSettingValueError,
    UnknownSettingKeyError,
)
from backend.app.config.settings_registry import (
    is_registered,
    registered_type_name,
    serialize_value,
    validate_value,
)
from backend.app.infrastructure.database.repositories import (
    SqliteSettingsRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


def update_settings(changes: Mapping[str, object]) -> None:
    """Apply a partial ``{key: value}`` map to the global settings scope.

    Validation-first and atomic: every key must be whitelisted and every
    value must pass its ``Settings`` field's own pydantic validation
    before anything is written, so a rejected patch stores nothing.
    ``None`` deletes the key's row (reset to default/environment); other
    values upsert through the repository with the registry's type name
    recorded as ``value_type``. Changes to restart-flagged keys take
    effect on the next launch (ADR-0019) — this never mutates the
    running process settings.
    """
    deletes: list[str] = []
    writes: list[tuple[str, str, str]] = []
    for key, value in changes.items():
        if not is_registered(key):
            raise UnknownSettingKeyError(key)
        if value is None:
            deletes.append(key)
            continue
        try:
            coerced = validate_value(key, value)
        except ValidationError as error:
            raise InvalidSettingValueError(key) from error
        writes.append((key, serialize_value(coerced), registered_type_name(key)))

    if not deletes and not writes:
        return

    with session_scope() as session:
        repository = SqliteSettingsRepository(session)
        for key in deletes:
            repository.delete(key, project_id=None)
        for key, serialized, value_type in writes:
            repository.set(key, serialized, value_type, project_id=None)
    LOGGER.info(
        "Settings updated: set=[%s] reset=[%s]",
        ", ".join(sorted(key for key, _, _ in writes)),
        ", ".join(sorted(deletes)),
    )
