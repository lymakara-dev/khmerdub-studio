"""Plugin system API and startup-validation tests (ADR-0022)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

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


@pytest.mark.anyio
async def test_startup_raises_on_conflicting_enabled_plugins(tmp_path: Path) -> None:
    plugins_dir = tmp_path / "plugins"
    _write_translation_plugin(plugins_dir, "translator-one", "TranslatorOne")
    _write_translation_plugin(plugins_dir, "translator-two", "TranslatorTwo")
    settings = Settings(
        environment="test",
        log_directory=tmp_path / "logs",
        data_directory=tmp_path,
        enabled_plugins="translator-one,translator-two",
    )

    with pytest.raises(PluginConfigurationError):
        async with _client(settings):
            pass
