"""Settings registry tests (ADR-0019)."""

import pytest
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.config.settings_registry import (
    REGISTERED_SETTINGS,
    default_value,
    get_registered,
    is_registered,
    registered_type_name,
    serialize_value,
    validate_value,
)

WHITELISTED_KEYS = {
    "queue_max_retries",
    "queue_ai_concurrency",
    "queue_render_concurrency",
    "whisper_model",
    "whisper_device",
    "ollama_host",
    "ollama_translation_model",
    "ollama_refinement_model",
    "mms_tts_model",
    "mms_tts_device",
    "preserve_intermediate_media",
    "ui_theme",
    "enabled_plugins",
}


def test_registry_whitelists_exactly_the_adr_0019_keys() -> None:
    """The whitelist is the ADR-0019 key set — nothing more, nothing less."""
    assert {item.key for item in REGISTERED_SETTINGS} == WHITELISTED_KEYS
    assert len(REGISTERED_SETTINGS) == len(WHITELISTED_KEYS)


def test_every_key_requires_restart_except_ui_theme() -> None:
    """Backend-consumed keys need a restart; the renderer applies theme live."""
    for item in REGISTERED_SETTINGS:
        assert item.requires_restart is (item.key != "ui_theme")


def test_every_registered_key_is_a_settings_field() -> None:
    """Registered keys map onto real pydantic fields — types derive from them."""
    for item in REGISTERED_SETTINGS:
        assert item.key in Settings.model_fields


def test_registration_lookup_helpers() -> None:
    """Membership and lookup reject anything outside the whitelist."""
    assert is_registered("queue_max_retries") is True
    assert is_registered("huggingface_token") is False
    assert get_registered("ui_theme").requires_restart is False
    with pytest.raises(KeyError):
        get_registered("huggingface_token")


def test_type_names_derive_from_the_pydantic_fields() -> None:
    """Type names come from the field annotations; literals report str."""
    expected = {
        "queue_max_retries": "int",
        "queue_ai_concurrency": "int",
        "queue_render_concurrency": "int",
        "whisper_model": "str",
        "whisper_device": "str",
        "ollama_host": "str",
        "ollama_translation_model": "str",
        "ollama_refinement_model": "str",
        "mms_tts_model": "str",
        "mms_tts_device": "str",
        "preserve_intermediate_media": "bool",
        "ui_theme": "str",
        "enabled_plugins": "str",
    }
    assert {
        item.key: registered_type_name(item.key) for item in REGISTERED_SETTINGS
    } == expected


def test_validate_value_coerces_stored_string_forms() -> None:
    """The DB stores strings; pydantic's lax coercion parses them back."""
    assert validate_value("queue_max_retries", "5") == 5
    assert validate_value("preserve_intermediate_media", "true") is True
    assert validate_value("preserve_intermediate_media", "false") is False
    assert validate_value("whisper_model", "small") == "small"


def test_validate_value_enforces_the_pydantic_int_ranges() -> None:
    """Field constraints (``ge``) are enforced, not re-implemented."""
    with pytest.raises(ValidationError):
        validate_value("queue_max_retries", -1)
    with pytest.raises(ValidationError):
        validate_value("queue_ai_concurrency", 0)
    with pytest.raises(ValidationError):
        validate_value("queue_render_concurrency", 0)
    assert validate_value("queue_max_retries", 0) == 0
    assert validate_value("queue_ai_concurrency", 2) == 2


def test_validate_value_enforces_the_ui_theme_choices() -> None:
    """``ui_theme`` accepts exactly the ADR-0019 literal choices."""
    for choice in ("light", "dark", "system"):
        assert validate_value("ui_theme", choice) == choice
    with pytest.raises(ValidationError):
        validate_value("ui_theme", "sepia")


def test_validate_value_rejects_type_mismatches() -> None:
    """Wrong-typed values fail the field's own validation."""
    with pytest.raises(ValidationError):
        validate_value("whisper_model", 5)
    with pytest.raises(ValidationError):
        validate_value("preserve_intermediate_media", "maybe")
    with pytest.raises(ValidationError):
        validate_value("queue_max_retries", "not-a-number")


def test_validate_value_rejects_unknown_keys() -> None:
    """Non-whitelisted keys never reach validation."""
    with pytest.raises(KeyError):
        validate_value("huggingface_token", "secret")
    with pytest.raises(KeyError):
        validate_value("no_such_key", 1)


def test_serialize_value_round_trips_through_validation() -> None:
    """Stored string forms parse back to the exact validated value."""
    cases: list[tuple[str, bool | int | str]] = [
        ("queue_max_retries", 7),
        ("preserve_intermediate_media", True),
        ("preserve_intermediate_media", False),
        ("ui_theme", "dark"),
        ("ollama_host", "http://localhost:11434"),
    ]
    for key, value in cases:
        assert validate_value(key, serialize_value(value)) == value


def test_default_value_matches_the_settings_defaults() -> None:
    """Defaults come from the pydantic field definitions."""
    assert default_value("queue_max_retries") == 3
    assert default_value("queue_ai_concurrency") == 1
    assert default_value("preserve_intermediate_media") is False
    assert default_value("ui_theme") == "system"
    assert default_value("whisper_model") == "large-v3"
    with pytest.raises(KeyError):
        default_value("huggingface_token")


def test_enabled_plugins_is_registered_and_round_trips() -> None:
    assert is_registered("enabled_plugins")
    assert registered_type_name("enabled_plugins") == "str"
    assert default_value("enabled_plugins") == ""
    assert validate_value("enabled_plugins", "foo,bar") == "foo,bar"
