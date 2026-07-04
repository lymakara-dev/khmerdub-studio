"""Structured JSON logging configuration."""

import json
import logging
import logging.config
from datetime import UTC, datetime
from pathlib import Path

from backend.app.infrastructure.logging.context import get_request_id


class JsonFormatter(logging.Formatter):
    """Format log records as machine-readable JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a log record without exposing arbitrary object state."""
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = get_request_id()
        if request_id is not None:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str, log_directory: Path) -> None:
    """Configure rotating file and console JSON logs."""
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "level": log_level,
                },
                "file": {
                    "class": "logging.handlers.RotatingFileHandler",
                    "filename": str(log_directory / "backend.log"),
                    "formatter": "json",
                    "level": log_level,
                    "maxBytes": 10_485_760,
                    "backupCount": 5,
                    "encoding": "utf-8",
                },
            },
            "root": {
                "handlers": ["console", "file"],
                "level": log_level,
            },
        }
    )
