"""Settings endpoint integration tests (part 20, Settings; ADR-0019).

Covers ``GET /api/v1/settings`` (every whitelisted key with effective
value, source attribution, type name, and ``requires_restart``) and
``PATCH /api/v1/settings`` (validated upsert through the Phase 4
repository — this phase's first-writer proof — ``null`` reset, and the
422 extension codes).
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.setting import Setting
from backend.app.infrastructure.database.repositories import (
    SqliteSettingsRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.main import create_app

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


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[AsyncClient]:
    """Serve the application over an in-process transport."""
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


def _stored_rows() -> list[Setting]:
    """Return every global-scope row actually stored in ``settings``."""
    with session_scope() as session:
        return SqliteSettingsRepository(session).list_for_scope(project_id=None)


# -- GET /settings ----------------------------------------------------------


def test_get_settings_lists_every_whitelisted_key(settings: Settings) -> None:
    """Every whitelisted key appears with the documented item shape."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/settings")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    items = payload["data"]
    assert {item["key"] for item in items} == WHITELISTED_KEYS
    for item in items:
        assert set(item) == {
            "key",
            "value",
            "source",
            "type",
            "requires_restart",
        }
        assert item["source"] == "default"
        assert item["requires_restart"] is (item["key"] != "ui_theme")


def test_get_settings_reports_defaults_types_and_values(
    settings: Settings,
) -> None:
    """Untouched keys report the pydantic defaults with derived type names."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/settings")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    by_key = {item["key"]: item for item in payload["data"]}
    assert by_key["queue_max_retries"]["value"] == 3
    assert by_key["queue_max_retries"]["type"] == "int"
    assert by_key["preserve_intermediate_media"]["value"] is False
    assert by_key["preserve_intermediate_media"]["type"] == "bool"
    assert by_key["ui_theme"]["value"] == "system"
    assert by_key["ui_theme"]["type"] == "str"
    assert by_key["whisper_model"]["value"] == "large-v3"
    assert by_key["whisper_model"]["type"] == "str"


def test_get_settings_reports_environment_source_and_env_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An env-set field reads as source environment even with a DB row."""
    monkeypatch.setenv("KHMERDUB_QUEUE_MAX_RETRIES", "7")
    env_settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path / "data",
    )

    async def scenario() -> tuple[int, dict[str, Any], Setting | None]:
        async with _client(env_settings) as client:
            patch_response = await client.patch(
                "/api/v1/settings", json={"queue_max_retries": 5}
            )
            assert patch_response.status_code == 200
            get_response = await client.get("/api/v1/settings")
            with session_scope() as session:
                row = SqliteSettingsRepository(session).get(
                    "queue_max_retries", project_id=None
                )
        return get_response.status_code, get_response.json(), row

    status_code, payload, row = asyncio.run(scenario())

    assert status_code == 200
    item = next(
        entry for entry in payload["data"] if entry["key"] == "queue_max_retries"
    )
    assert item["value"] == 7
    assert item["source"] == "environment"
    # The override is stored (it applies once the env var is unset) but
    # shadowed by the explicit environment value.
    assert row is not None
    assert row.value == "5"


# -- PATCH /settings --------------------------------------------------------


def test_patch_round_trip_writes_real_rows_and_updates_get(
    settings: Settings,
) -> None:
    """PATCH persists typed rows in the ``settings`` table (first writer)."""

    async def scenario() -> tuple[int, dict[str, Any], list[Setting]]:
        async with _client(settings) as client:
            response = await client.patch(
                "/api/v1/settings",
                json={
                    "queue_max_retries": 5,
                    "preserve_intermediate_media": True,
                    "ui_theme": "dark",
                },
            )
            rows = _stored_rows()
        return response.status_code, response.json(), rows

    status_code, payload, rows = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    by_key = {item["key"]: item for item in payload["data"]}
    assert by_key["queue_max_retries"]["value"] == 5
    assert by_key["queue_max_retries"]["source"] == "database"
    assert by_key["preserve_intermediate_media"]["value"] is True
    assert by_key["ui_theme"]["value"] == "dark"
    assert by_key["whisper_model"]["source"] == "default"

    stored = {row.key: row for row in rows}
    assert set(stored) == {
        "queue_max_retries",
        "preserve_intermediate_media",
        "ui_theme",
    }
    retries_row = stored["queue_max_retries"]
    assert (retries_row.value, retries_row.value_type) == ("5", "int")
    preserve_row = stored["preserve_intermediate_media"]
    assert (preserve_row.value, preserve_row.value_type) == ("true", "bool")
    theme_row = stored["ui_theme"]
    assert (theme_row.value, theme_row.value_type) == ("dark", "str")


def test_patch_twice_upserts_a_single_row(settings: Settings) -> None:
    """Repository upsert semantics: patching a key twice keeps one row."""

    async def scenario() -> tuple[int, list[Setting]]:
        async with _client(settings) as client:
            first = await client.patch(
                "/api/v1/settings", json={"queue_max_retries": 5}
            )
            assert first.status_code == 200
            second = await client.patch(
                "/api/v1/settings", json={"queue_max_retries": 6}
            )
            rows = _stored_rows()
        return second.status_code, rows

    status_code, rows = asyncio.run(scenario())

    assert status_code == 200
    assert len(rows) == 1
    assert rows[0].key == "queue_max_retries"
    assert rows[0].value == "6"


def test_patch_null_deletes_the_row_and_resets_to_default(
    settings: Settings,
) -> None:
    """``null`` removes the stored override; GET reverts to the default."""

    async def scenario() -> tuple[int, dict[str, Any], list[Setting]]:
        async with _client(settings) as client:
            seeded = await client.patch(
                "/api/v1/settings", json={"queue_max_retries": 5}
            )
            assert seeded.status_code == 200
            reset = await client.patch(
                "/api/v1/settings", json={"queue_max_retries": None}
            )
            assert reset.status_code == 200
            response = await client.get("/api/v1/settings")
            rows = _stored_rows()
        return response.status_code, response.json(), rows

    status_code, payload, rows = asyncio.run(scenario())

    assert status_code == 200
    item = next(
        entry for entry in payload["data"] if entry["key"] == "queue_max_retries"
    )
    assert item["value"] == 3
    assert item["source"] == "default"
    assert rows == []


def test_patch_unknown_key_returns_422(settings: Settings) -> None:
    """Non-whitelisted keys — including real Settings fields — are rejected."""

    async def scenario() -> tuple[
        tuple[int, dict[str, Any]], tuple[int, dict[str, Any]]
    ]:
        async with _client(settings) as client:
            arbitrary = await client.patch(
                "/api/v1/settings", json={"no_such_key": 1}
            )
            unlisted_field = await client.patch(
                "/api/v1/settings", json={"huggingface_token": "secret"}
            )
        return (
            (arbitrary.status_code, arbitrary.json()),
            (unlisted_field.status_code, unlisted_field.json()),
        )

    arbitrary, unlisted_field = asyncio.run(scenario())

    for status_code, payload in (arbitrary, unlisted_field):
        assert status_code == 422
        assert payload["success"] is False
        assert payload["error"]["code"] == "UNKNOWN_SETTING_KEY"
        assert payload["error"]["recoverable"] is True
    assert "huggingface_token" in unlisted_field[1]["error"]["message"]


def test_patch_type_invalid_values_return_422_per_type(
    settings: Settings,
) -> None:
    """Range, boolean, string, and literal validation each reject via 422."""
    invalid_payloads: list[dict[str, Any]] = [
        {"queue_max_retries": -1},  # int range: ge=0
        {"queue_ai_concurrency": 0},  # int range: ge=1
        {"queue_ai_concurrency": 9999},  # int range: le=8 (Phase 25 QA fix)
        {"queue_render_concurrency": 9999},  # int range: le=32 (Phase 25 QA fix)
        {"preserve_intermediate_media": "maybe"},  # bool
        {"whisper_model": 5},  # str given an int
        {"ui_theme": "sepia"},  # literal choices
    ]

    async def scenario() -> tuple[list[tuple[int, dict[str, Any]]], list[Setting]]:
        results: list[tuple[int, dict[str, Any]]] = []
        async with _client(settings) as client:
            for body in invalid_payloads:
                response = await client.patch("/api/v1/settings", json=body)
                results.append((response.status_code, response.json()))
            rows = _stored_rows()
        return results, rows

    results, rows = asyncio.run(scenario())

    for status_code, payload in results:
        assert status_code == 422
        assert payload["success"] is False
        assert payload["error"]["code"] == "INVALID_SETTING_VALUE"
        assert payload["error"]["recoverable"] is True
    assert rows == []


def test_patch_is_atomic_across_the_whole_map(settings: Settings) -> None:
    """One bad entry rejects the entire patch; nothing is stored."""

    async def scenario() -> tuple[int, dict[str, Any], list[Setting]]:
        async with _client(settings) as client:
            response = await client.patch(
                "/api/v1/settings",
                json={"queue_max_retries": 5, "no_such_key": 1},
            )
            rows = _stored_rows()
        return response.status_code, response.json(), rows

    status_code, payload, rows = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "UNKNOWN_SETTING_KEY"
    assert rows == []


def test_patch_empty_map_is_a_no_op(settings: Settings) -> None:
    """An empty map succeeds and stores nothing."""

    async def scenario() -> tuple[int, dict[str, Any], list[Setting]]:
        async with _client(settings) as client:
            response = await client.patch("/api/v1/settings", json={})
            rows = _stored_rows()
        return response.status_code, response.json(), rows

    status_code, payload, rows = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert {item["source"] for item in payload["data"]} == {"default"}
    assert rows == []
