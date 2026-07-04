"""Environment-backed configuration for the backend."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings loaded from defaults and environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="KHMERDUB_",
        extra="ignore",
    )

    app_name: str = "KhmerDub Studio Backend"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_directory: Path = Path("logs/application")
    data_directory: Path = Path("backend/data")
    database_url: str | None = None

    @model_validator(mode="after")
    def resolve_database_url(self) -> Self:
        """Derive the default SQLite URL from the configured data directory."""
        if self.database_url is None:
            database_path = (self.data_directory / "khmerdub.sqlite3").resolve()
            self.database_url = f"sqlite:///{database_path.as_posix()}"
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the validated process configuration."""
    return Settings()
