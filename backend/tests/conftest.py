"""Shared backend test fixtures."""

from pathlib import Path

import pytest

from backend.app.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Return isolated test configuration."""
    return Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path / "data",
    )
