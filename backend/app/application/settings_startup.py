"""Startup application of stored settings overrides (ADR-0019).

Called from the application lifespan AFTER ``initialize_database`` (the
override rows live in the ``settings`` table) and BEFORE
``initialize_queue_engine`` — which constructs the RetryPolicy,
concurrency limits, resource thresholds, and (through the stage
registry) every provider from ``Settings`` — so all construction-time
consumers see the effective values. Ordering is load-bearing; a
dedicated integration test pins it.

Precedence: pydantic defaults < DB override < environment. A field the
operator set explicitly (detected via ``Settings.model_fields_set``,
which records environment/``.env``/constructor-supplied fields) is
never overridden by the database — an explicit environment variable is
deliberate operator intent and the only way to recover from a bad
stored value without deleting rows.
"""

import logging

from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.config.settings_registry import is_registered, validate_value
from backend.app.infrastructure.database.repositories import (
    SqliteSettingsRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)


def apply_settings_overrides(settings: Settings) -> None:
    """Apply validated global-scope DB overrides onto the process settings.

    Invalid stored values are logged and skipped — a bad row must never
    prevent the backend from starting. Applied values are written
    straight into the model's ``__dict__`` rather than assigned: plain
    assignment would add the field to ``model_fields_set`` and destroy
    the environment-vs-database source attribution the settings API and
    this precedence rule both rely on. Values are validated first via
    the field's own pydantic validation (:func:`validate_value`).
    """
    with session_scope() as session:
        rows = SqliteSettingsRepository(session).list_for_scope(project_id=None)

    applied: list[str] = []
    for row in rows:
        if not is_registered(row.key):
            LOGGER.warning(
                "Ignoring stored setting outside the whitelist: %s", row.key
            )
            continue
        if row.key in settings.model_fields_set:
            LOGGER.info(
                "Environment value overrides stored setting: %s", row.key
            )
            continue
        try:
            value = validate_value(row.key, row.value)
        except ValidationError:
            LOGGER.warning(
                "Skipping invalid stored setting %s=%r", row.key, row.value
            )
            continue
        settings.__dict__[row.key] = value
        applied.append(row.key)

    if applied:
        LOGGER.info(
            "Applied stored settings overrides: %s", ", ".join(sorted(applied))
        )
