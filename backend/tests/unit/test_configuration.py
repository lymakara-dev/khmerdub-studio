"""Configuration loading tests."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.app.config import Settings


def test_settings_derive_sqlite_url_from_data_directory(tmp_path: Path) -> None:
    """The default database location follows the configured data directory."""
    settings = Settings(data_directory=tmp_path)

    assert settings.database_url == f"sqlite:///{tmp_path / 'khmerdub.sqlite3'}"


def test_settings_reject_invalid_port() -> None:
    """Invalid network ports fail configuration validation."""
    with pytest.raises(ValidationError):
        Settings(port=0)
