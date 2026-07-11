"""Provider endpoint integration tests (part 20, Providers; ADR-0019).

Covers ``GET /api/v1/providers`` (metadata only — id/name/category from
the registry's constructed providers, with a dedicated test proving no
model load happens), ``GET /api/v1/providers/health`` (health checks on
all four, against fakes so no real Whisper/Ollama/Pyannote/MMS model is
ever touched), and ``POST /api/v1/providers/test`` (health check for
one provider by id, plus the unknown-id 404).
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.providers.base import BaseProvider, ProviderHealth, ProviderStatus
from backend.app.providers.faster_whisper_provider import FasterWhisperProvider
from backend.app.providers.mms_tts_provider import MmsTtsProvider
from backend.app.providers.ollama_translation_provider import (
    OllamaTranslationProvider,
)
from backend.app.providers.pyannote_diarization_provider import (
    PyannoteDiarizationProvider,
)
from backend.app.providers.registry import (
    ProviderCategory,
    ProviderRegistry,
    default_provider_registry,
)

_REAL_PROVIDER_CLASSES = (
    FasterWhisperProvider,
    PyannoteDiarizationProvider,
    OllamaTranslationProvider,
    MmsTtsProvider,
)


@asynccontextmanager
async def _client(
    settings: Settings, *, registry_override: ProviderRegistry | None = None
) -> AsyncIterator[AsyncClient]:
    """Serve the application over an in-process transport.

    ``registry_override`` substitutes a fake ``ProviderRegistry`` for
    the FastAPI-resolved one (mirroring ``create_app``'s own
    ``get_settings`` override) so health-check tests never touch a real
    Whisper/Ollama/Pyannote/MMS provider.
    """
    app = create_app(settings)
    if registry_override is not None:
        app.dependency_overrides[default_provider_registry] = lambda: registry_override
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


class _FakeProvider(BaseProvider):
    """A minimal fake covering only what the provider router calls.

    The router only ever reads ``id``/``name`` and awaits
    ``health_check()`` — never a category's ``transcribe``/
    ``translate``/``synthesize``/``detect_speakers`` — so one fake shape
    serves all four categories rather than four separate fakes.
    """

    def __init__(self, provider_id: str, name: str, health: ProviderHealth) -> None:
        self.id = provider_id
        self.name = name
        self._health = health

    async def initialize(self) -> None:
        """No-op: the fake has nothing to load."""

    async def health_check(self) -> ProviderHealth:
        """Return the canned health passed at construction."""
        return self._health

    async def shutdown(self) -> None:
        """No-op: the fake holds no resources."""


def _health(
    provider_status: ProviderStatus, *, model: str, model_loaded: bool
) -> ProviderHealth:
    return ProviderHealth(
        status=provider_status,
        version="1.2.3",
        model=model,
        model_loaded=model_loaded,
    )


def _fake_registry() -> ProviderRegistry:
    """A registry of four fake providers with distinct, checkable health."""
    registry = ProviderRegistry()
    registry.register(
        ProviderCategory.SPEECH,
        _FakeProvider(
            "fake-speech",
            "Fake Speech",
            _health(ProviderStatus.OK, model="fake-speech-model", model_loaded=True),
        ),
    )
    registry.register(
        ProviderCategory.DIARIZATION,
        _FakeProvider(
            "fake-diarization",
            "Fake Diarization",
            _health(
                ProviderStatus.OK, model="fake-diarization-model", model_loaded=False
            ),
        ),
    )
    registry.register(
        ProviderCategory.TRANSLATION,
        _FakeProvider(
            "fake-translation",
            "Fake Translation",
            _health(
                ProviderStatus.UNAVAILABLE,
                model="fake-translation-model",
                model_loaded=False,
            ),
        ),
    )
    registry.register(
        ProviderCategory.TTS,
        _FakeProvider(
            "fake-tts",
            "Fake TTS",
            _health(ProviderStatus.OK, model="fake-tts-model", model_loaded=True),
        ),
    )
    return registry


# -- GET /providers -----------------------------------------------------------


def test_get_providers_lists_the_four_categories_with_real_ids(
    settings: Settings,
) -> None:
    """Every category appears with the real registry's stable id/name."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/providers")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    items = payload["data"]
    assert {item["category"] for item in items} == {
        "speech",
        "diarization",
        "translation",
        "tts",
    }
    by_category = {item["category"]: item for item in items}
    assert by_category["speech"] == {
        "id": "faster-whisper",
        "name": "Faster-Whisper",
        "category": "speech",
    }
    assert by_category["diarization"]["id"] == "pyannote"
    assert by_category["translation"]["id"] == "ollama"
    assert by_category["tts"]["id"] == "mms-tts"


def test_get_providers_never_triggers_a_model_load(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``GET /providers`` is metadata-only (ADR-0019).

    Every concrete provider's ``initialize()`` — part 18's documented
    load hook, the method each provider's ``transcribe``/``translate``/
    ``detect_speakers``/``synthesize`` calls before touching its model —
    is patched to record a call and raise. The endpoint must still
    succeed, proving construction (``default_provider_registry()``)
    alone never loads anything.
    """
    calls: list[str] = []

    async def _guard(self: BaseProvider) -> None:
        calls.append(self.id)
        raise AssertionError(f"{self.id}.initialize() must not be called")

    for provider_cls in _REAL_PROVIDER_CLASSES:
        monkeypatch.setattr(provider_cls, "initialize", _guard)

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get("/api/v1/providers")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert len(payload["data"]) == 4
    assert calls == []


# -- GET /providers/health ----------------------------------------------------


def test_get_providers_health_reports_all_four_against_fakes(
    settings: Settings,
) -> None:
    """Health checks run against fakes — no real model is ever touched."""
    registry = _fake_registry()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings, registry_override=registry) as client:
            response = await client.get("/api/v1/providers/health")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    items = payload["data"]
    assert len(items) == 4
    by_id = {item["id"]: item for item in items}
    assert by_id["fake-speech"] == {
        "id": "fake-speech",
        "name": "Fake Speech",
        "category": "speech",
        "status": "ok",
        "version": "1.2.3",
        "model": "fake-speech-model",
        "model_loaded": True,
    }
    assert by_id["fake-translation"]["status"] == "unavailable"
    assert by_id["fake-translation"]["model_loaded"] is False


# -- POST /providers/test -----------------------------------------------------


def test_post_providers_test_runs_health_check_for_one_provider(
    settings: Settings,
) -> None:
    """Only the named provider's ``health_check()`` result is returned."""
    registry = _fake_registry()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings, registry_override=registry) as client:
            response = await client.post(
                "/api/v1/providers/test", json={"provider_id": "fake-translation"}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert payload["data"]["id"] == "fake-translation"
    assert payload["data"]["category"] == "translation"
    assert payload["data"]["status"] == "unavailable"


def test_post_providers_test_unknown_id_returns_404(settings: Settings) -> None:
    """An unrecognized ``provider_id`` returns the structured 404 code."""
    registry = _fake_registry()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings, registry_override=registry) as client:
            response = await client.post(
                "/api/v1/providers/test", json={"provider_id": "no-such-provider"}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["success"] is False
    assert payload["error"]["code"] == "PROVIDER_NOT_FOUND"
    assert payload["error"]["recoverable"] is True
