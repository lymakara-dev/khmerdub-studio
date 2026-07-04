"""Structured logging tests."""

import json
import logging

from backend.app.infrastructure.logging.configuration import JsonFormatter


def test_json_formatter_emits_required_fields() -> None:
    """Structured logs contain the required baseline fields."""
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="backend ready",
        args=(),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["severity"] == "INFO"
    assert payload["logger"] == "test"
    assert payload["message"] == "backend ready"
    assert "timestamp" in payload
