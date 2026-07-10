"""Configuration loading tests."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.config import Settings


def test_settings_derive_sqlite_url_from_data_directory(tmp_path: Path) -> None:
    """The default database location follows the configured data directory."""
    settings = Settings(data_directory=tmp_path)

    assert settings.database_url == f"sqlite:///{tmp_path / 'khmerdub.sqlite3'}"


def test_settings_default_whisper_configuration() -> None:
    """Speech-recognition defaults follow ADR-0011 / part 23."""
    settings = Settings()

    assert settings.whisper_model == "large-v3"
    assert settings.whisper_device == "auto"
    assert settings.whisper_compute_type == "auto"


def test_settings_default_huggingface_token_is_none() -> None:
    """No token is required for the fallback path to work (ADR-0012)."""
    settings = Settings()

    assert settings.huggingface_token is None


def test_settings_reject_invalid_port() -> None:
    """Invalid network ports fail configuration validation."""
    with pytest.raises(ValidationError):
        Settings(port=0)


def test_settings_default_mms_tts_configuration() -> None:
    """TTS defaults follow ADR-0015."""
    settings = Settings()

    assert settings.mms_tts_model == "facebook/mms-tts-khm"
    assert settings.mms_tts_device == "auto"


def test_settings_default_preserve_intermediate_media_is_false() -> None:
    """Derived-media cleanup runs by default; preserving is opt-in (ADR-0017)."""
    settings = Settings()

    assert settings.preserve_intermediate_media is False


def test_settings_default_ui_theme_is_system() -> None:
    """The theme follows the OS by default and rejects unknown values (ADR-0019)."""
    settings = Settings()

    assert settings.ui_theme == "system"
    with pytest.raises(ValidationError):
        Settings(ui_theme="sepia")
