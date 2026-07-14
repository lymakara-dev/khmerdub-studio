"""Plugin system API and startup-validation tests (ADR-0022)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.providers.plugin_loader import PluginConfigurationError

_TRANSLATION_PROVIDER_MODULE = '''
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.base import ProviderHealth, ProviderStatus


class {class_name}(TranslationProvider):
    id = "{plugin_name}"
    name = "Fixture Translator"

    async def initialize(self) -> None:
        pass

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="1.0.0",
            model="fixture",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        pass

    async def translate(self, text: str) -> str:
        return f"[km] {{text}}"

    async def translate_batch(self, texts):
        return tuple(f"[km] {{t}}" for t in texts)

    async def supported_languages(self):
        return ("km",)

    async def refine(self, text: str) -> str:
        return text

    async def refine_batch(self, texts):
        return tuple(texts)
'''


def _write_translation_plugin(plugins_dir: Path, name: str, class_name: str) -> None:
    plugin_dir = plugins_dir / name
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.toml").write_text(
        f'name = "{name}"\n'
        'version = "1.0.0"\n'
        'provider_type = "translation"\n'
        f'entry_point = "provider:{class_name}"\n'
        'minimum_sdk_version = "1.0.0"\n',
        encoding="utf-8",
    )
    (plugin_dir / "provider.py").write_text(
        _TRANSLATION_PROVIDER_MODULE.format(class_name=class_name, plugin_name=name),
        encoding="utf-8",
    )


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        yield client


def test_startup_raises_on_conflicting_enabled_plugins(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "translator-one", "TranslatorOne")
    _write_translation_plugin(plugins_dir, "translator-two", "TranslatorTwo")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="translator-one,translator-two",
    )

    async def scenario() -> None:
        async with _client(settings):
            pass

    with pytest.raises(PluginConfigurationError):
        asyncio.run(scenario())


def test_list_plugins_reports_a_loaded_and_enabled_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(
        plugins_dir, "fixture-translator", "FixtureTranslationProvider"
    )
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="fixture-translator",
    )

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/plugins")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    body = payload["data"]
    assert len(body) == 1
    assert body[0]["name"] == "fixture-translator"
    assert body[0]["provider_type"] == "translation"
    assert body[0]["status"] == "loaded"
    assert body[0]["enabled"] is True
    assert body[0]["error"] is None


def test_list_plugins_reports_a_loaded_but_disabled_plugin(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(
        plugins_dir, "fixture-translator", "FixtureTranslationProvider"
    )
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="",
    )

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/plugins")
        return response.json()

    payload = asyncio.run(scenario())

    body = payload["data"]
    assert body[0]["status"] == "disabled"
    assert body[0]["enabled"] is False


def test_list_plugins_reports_a_failed_plugin_with_its_reason(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    plugin_dir = plugins_dir / "bad-manifest"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.toml").write_text("not [ valid toml", encoding="utf-8")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
    )

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/plugins")
        return response.json()

    payload = asyncio.run(scenario())

    body = payload["data"]
    assert body[0]["name"] == "bad-manifest"
    assert body[0]["status"] == "failed"
    assert body[0]["provider_type"] is None
    assert body[0]["error"] is not None


def test_list_plugins_returns_empty_list_when_no_plugins_directory(
    tmp_path: Path,
) -> None:
    settings = Settings(
        environment="test", log_directory=tmp_path / "logs", data_directory=tmp_path
    )

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/plugins")
        return response.json()

    payload = asyncio.run(scenario())

    assert payload["data"] == []
