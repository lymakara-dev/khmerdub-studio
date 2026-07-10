"""Settings read use cases (ADR-0019)."""

import logging
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.config.settings_registry import (
    REGISTERED_SETTINGS,
    default_value,
    registered_type_name,
    validate_value,
)
from backend.app.infrastructure.database.repositories import (
    SqliteSettingsRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)

SettingSource = Literal["default", "database", "environment"]


@dataclass(frozen=True, slots=True)
class EffectiveSetting:
    """One whitelisted setting with its effective value and provenance."""

    key: str
    value: bool | int | str
    source: SettingSource
    type_name: str
    requires_restart: bool


def list_effective_settings(settings: Settings) -> list[EffectiveSetting]:
    """Return every whitelisted key with its effective value and source.

    "Effective" means the value the NEXT launch resolves — precedence
    pydantic default < database row < environment — so a fresh PATCH is
    reflected immediately with source ``database`` while
    ``requires_restart`` tells the caller the running process may still
    differ. Environment detection uses ``model_fields_set``, which the
    startup override pass deliberately leaves untouched. An invalid
    stored value is reported at its default (the startup pass would skip
    it too), logged, and never fatal.
    """
    with session_scope() as session:
        rows = SqliteSettingsRepository(session).list_for_scope(project_id=None)
    stored = {row.key: row for row in rows}

    effective: list[EffectiveSetting] = []
    for registered in REGISTERED_SETTINGS:
        key = registered.key
        value: bool | int | str
        source: SettingSource
        if key in settings.model_fields_set:
            value, source = getattr(settings, key), "environment"
        elif key in stored:
            try:
                value, source = validate_value(key, stored[key].value), "database"
            except ValidationError:
                LOGGER.warning(
                    "Reporting default for invalid stored setting %s", key
                )
                value, source = default_value(key), "default"
        else:
            value, source = default_value(key), "default"
        effective.append(
            EffectiveSetting(
                key=key,
                value=value,
                source=source,
                type_name=registered_type_name(key),
                requires_restart=registered.requires_restart,
            )
        )
    return effective
