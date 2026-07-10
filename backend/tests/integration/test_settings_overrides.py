"""Startup settings-override tests (ADR-0019).

Covers the precedence matrix (pydantic default < DB override <
environment), the invalid-stored-value skip, and — the ADR's
load-bearing risk — the ORDERING PIN: an override stored before launch
must be visible to the queue engine's construction, so the engine's
``RetryPolicy`` and concurrency limits are built from the overridden
values, not the defaults.
"""

import asyncio
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from backend.app.application.queue.engine import get_scheduler
from backend.app.application.settings_startup import apply_settings_overrides
from backend.app.config import Settings
from backend.app.domain.value_objects.stage import PipelineKind
from backend.app.infrastructure.database.repositories import (
    SqliteSettingsRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)
from backend.app.main import create_app


@pytest.fixture
def database(settings: Settings) -> Iterator[Settings]:
    """Provide an initialized per-test database, disposed afterwards."""
    initialize_database(settings)
    try:
        yield settings
    finally:
        dispose_database()


def _seed(key: str, value: str, value_type: str) -> None:
    """Store one global-scope settings row directly via the repository."""
    with session_scope() as session:
        SqliteSettingsRepository(session).set(
            key, value, value_type, project_id=None
        )


# -- precedence matrix ------------------------------------------------------


def test_defaults_survive_when_no_rows_exist(database: Settings) -> None:
    """Default only: with an empty table the pydantic defaults stand."""
    apply_settings_overrides(database)

    assert database.queue_max_retries == 3
    assert database.preserve_intermediate_media is False
    assert database.ui_theme == "system"


def test_db_override_applies_when_the_field_is_not_env_set(
    database: Settings,
) -> None:
    """DB only: stored rows override defaults across every registered type."""
    _seed("queue_max_retries", "9", "int")
    _seed("preserve_intermediate_media", "true", "bool")
    _seed("ui_theme", "dark", "str")
    _seed("whisper_model", "small", "str")

    apply_settings_overrides(database)

    assert database.queue_max_retries == 9
    assert database.preserve_intermediate_media is True
    assert database.ui_theme == "dark"
    assert database.whisper_model == "small"


def test_env_set_field_stands_without_a_db_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Env only: an environment-set field simply keeps its value."""
    monkeypatch.setenv("KHMERDUB_QUEUE_MAX_RETRIES", "7")
    settings = Settings(environment="test", data_directory=tmp_path / "data")
    initialize_database(settings)
    try:
        apply_settings_overrides(settings)
    finally:
        dispose_database()

    assert settings.queue_max_retries == 7


def test_env_set_field_is_never_overridden_by_the_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DB + env: the explicitly set environment variable wins (ADR-0019)."""
    monkeypatch.setenv("KHMERDUB_QUEUE_MAX_RETRIES", "7")
    settings = Settings(environment="test", data_directory=tmp_path / "data")
    initialize_database(settings)
    try:
        _seed("queue_max_retries", "9", "int")
        _seed("queue_ai_concurrency", "3", "int")
        apply_settings_overrides(settings)
    finally:
        dispose_database()

    assert settings.queue_max_retries == 7
    assert settings.queue_ai_concurrency == 3


# -- robustness -------------------------------------------------------------


def test_invalid_stored_value_is_skipped_with_a_warning(
    database: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    """A bad row is logged and skipped; valid siblings still apply."""
    _seed("queue_max_retries", "not-a-number", "int")
    _seed("queue_ai_concurrency", "0", "int")  # violates ge=1
    _seed("whisper_model", "small", "str")

    with caplog.at_level(logging.WARNING):
        apply_settings_overrides(database)

    assert database.queue_max_retries == 3
    assert database.queue_ai_concurrency == 1
    assert database.whisper_model == "small"
    warned = [record.getMessage() for record in caplog.records]
    assert any("queue_max_retries" in message for message in warned)
    assert any("queue_ai_concurrency" in message for message in warned)


def test_non_whitelisted_stored_key_is_ignored(
    database: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    """Rows outside the whitelist never touch the process settings."""
    _seed("huggingface_token", "leaked", "str")
    _seed("made_up_key", "1", "int")

    with caplog.at_level(logging.WARNING):
        apply_settings_overrides(database)

    assert database.huggingface_token is None
    warned = [record.getMessage() for record in caplog.records]
    assert any("huggingface_token" in message for message in warned)
    assert any("made_up_key" in message for message in warned)


def test_override_application_preserves_env_detection(
    database: Settings,
) -> None:
    """Applied overrides must not register as explicitly set fields.

    ``model_fields_set`` is the environment-detection record for both the
    precedence rule and the API's source attribution; the override write
    deliberately bypasses it.
    """
    _seed("queue_max_retries", "9", "int")

    apply_settings_overrides(database)

    assert database.queue_max_retries == 9
    assert "queue_max_retries" not in database.model_fields_set


# -- the ordering pin (ADR-0019's load-bearing risk) ------------------------


def test_startup_overrides_reach_the_queue_engine_construction(
    settings: Settings,
) -> None:
    """A queue-tuning row stored before launch shapes the engine itself.

    The full application lifespan runs against a database seeded before
    startup; the scheduler must have been CONSTRUCTED with the overridden
    retry/concurrency values — proof the override pass runs before
    ``initialize_queue_engine``. Construction inputs have no public
    surface, so the pin reads the scheduler's private fields on purpose.
    """
    initialize_database(settings)
    _seed("queue_max_retries", "9", "int")
    _seed("queue_ai_concurrency", "3", "int")
    dispose_database()

    async def scenario() -> tuple[int, int, int]:
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            scheduler = get_scheduler()
            return (
                scheduler._retry_policy._max_retries,
                scheduler._limits[PipelineKind.AI],
                settings.queue_max_retries,
            )

    engine_max_retries, engine_ai_limit, applied_value = asyncio.run(scenario())

    assert engine_max_retries == 9
    assert engine_ai_limit == 3
    assert applied_value == 9


def test_startup_continues_when_a_stored_value_is_invalid(
    settings: Settings,
) -> None:
    """A bad row never prevents launch; the engine gets the default."""
    initialize_database(settings)
    _seed("queue_max_retries", "not-a-number", "int")
    dispose_database()

    async def scenario() -> int:
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            return get_scheduler()._retry_policy._max_retries

    assert asyncio.run(scenario()) == 3
