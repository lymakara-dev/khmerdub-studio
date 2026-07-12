"""``ProviderIdleUnloader`` tests (ADR-0020 WP-1).

Uses fake providers (``BaseProvider`` doubles with a ``shutdown()`` spy)
registered on a real ``ProviderRegistry`` — exactly the object
``app.application.queue.engine`` threads into both the stage registry and
this unloader, so these tests exercise the same wiring shape production
uses. No ``pytest-asyncio`` in this project's dev dependencies (mirrors
``test_scheduler.py``'s own convention): each async scenario is driven
through a plain ``asyncio.run(...)`` call inside a sync ``def test_...``.
"""

import asyncio

from backend.app.application.queue.provider_idle_unloader import ProviderIdleUnloader
from backend.app.domain.value_objects.stage import Stage
from backend.app.providers.base import BaseProvider, ProviderHealth, ProviderStatus
from backend.app.providers.registry import ProviderCategory, ProviderRegistry


class _FakeProvider(BaseProvider):
    """A minimal provider double that counts ``shutdown()`` calls."""

    id = "fake"
    name = "Fake"

    def __init__(self) -> None:
        self.shutdown_count = 0

    async def initialize(self) -> None:
        return None

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            status=ProviderStatus.OK, version="1", model="fake", model_loaded=True
        )

    async def shutdown(self) -> None:
        self.shutdown_count += 1


def _registry_with_fakes() -> tuple[ProviderRegistry, _FakeProvider, _FakeProvider]:
    """Build a registry with fake speech/translation providers.

    Translation is deliberately included in the registry (as production
    always has one registered) even though ``ProviderIdleUnloader``
    never targets it (module docstring) — this lets a test assert the
    unloader truly never touches it.
    """
    speech = _FakeProvider()
    translation = _FakeProvider()
    registry = ProviderRegistry()
    registry.register(ProviderCategory.SPEECH, speech)
    registry.register(ProviderCategory.TRANSLATION, translation)
    return registry, speech, translation


def test_unload_idle_does_not_fire_before_the_timeout() -> None:
    """No shutdown() call while the category is within its idle window."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=60.0)

    async def scenario() -> None:
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=0.0)
        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=1.0)
        await unloader.unload_idle(now=30.0)

    asyncio.run(scenario())

    assert speech.shutdown_count == 0


def test_unload_idle_fires_once_the_timeout_elapses() -> None:
    """``shutdown()`` runs once the category has been idle long enough."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=60.0)

    async def scenario() -> None:
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=0.0)
        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=1.0)
        await unloader.unload_idle(now=61.0)

    asyncio.run(scenario())

    assert speech.shutdown_count == 1


def test_unload_idle_does_not_repeat_shutdown_every_poll_tick() -> None:
    """Once unloaded, staying idle doesn't call ``shutdown()`` again and again."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=60.0)

    async def scenario() -> None:
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=0.0)
        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=1.0)
        await unloader.unload_idle(now=61.0)
        await unloader.unload_idle(now=62.0)
        await unloader.unload_idle(now=63.0)

    asyncio.run(scenario())

    assert speech.shutdown_count == 1


def test_unload_idle_never_fires_while_the_stage_is_still_running() -> None:
    """A category with an in-flight stage is never unloaded, however long it runs."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=1.0)

    async def scenario() -> tuple[int, int, int]:
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=0.0)
        # No mark_finished yet: the stage is still "running" from the
        # unloader's point of view, however long real time has elapsed.
        await unloader.unload_idle(now=1_000.0)
        still_running_count = speech.shutdown_count

        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=1_000.0)
        await unloader.unload_idle(now=1_000.5)
        just_after_finish_count = speech.shutdown_count

        await unloader.unload_idle(now=1_001.5)
        after_window_count = speech.shutdown_count
        return still_running_count, just_after_finish_count, after_window_count

    still_running, just_after_finish, after_window = asyncio.run(scenario())

    assert still_running == 0
    assert just_after_finish == 0  # still within the window post-finish
    assert after_window == 1


def test_translation_category_is_never_tracked_or_unloaded() -> None:
    """Ollama/TRANSLATION is deliberately excluded (module docstring)."""
    registry, _speech, translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=0.0)

    async def scenario() -> None:
        unloader.mark_started(Stage.TRANSLATION, now=0.0)
        unloader.mark_finished(Stage.TRANSLATION, now=0.0)
        await unloader.unload_idle(now=1_000.0)

    asyncio.run(scenario())

    assert translation.shutdown_count == 0


def test_non_provider_stages_are_ignored() -> None:
    """Stages with no provider category (validate, rendering, ...) are no-ops."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=0.0)

    async def scenario() -> None:
        unloader.mark_started(Stage.VALIDATE, now=0.0)
        unloader.mark_finished(Stage.VALIDATE, now=0.0)
        unloader.mark_started(Stage.RENDERING, now=0.0)
        unloader.mark_finished(Stage.RENDERING, now=0.0)
        await unloader.unload_idle(now=1_000.0)

    asyncio.run(scenario())

    assert speech.shutdown_count == 0


def test_activity_resets_the_idle_clock() -> None:
    """Fresh activity after a shutdown resets the window before the next one."""
    registry, speech, _translation = _registry_with_fakes()
    unloader = ProviderIdleUnloader(registry, idle_timeout_seconds=10.0)

    async def scenario() -> tuple[int, int, int]:
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=0.0)
        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=0.0)
        await unloader.unload_idle(now=11.0)
        first_count = speech.shutdown_count

        # New activity (a later job's speech-recognition stage) resets the clock.
        unloader.mark_started(Stage.SPEECH_RECOGNITION, now=11.0)
        unloader.mark_finished(Stage.SPEECH_RECOGNITION, now=12.0)
        await unloader.unload_idle(now=15.0)
        second_count = speech.shutdown_count

        await unloader.unload_idle(now=23.0)
        third_count = speech.shutdown_count
        return first_count, second_count, third_count

    first_count, second_count, third_count = asyncio.run(scenario())

    assert first_count == 1
    assert second_count == 1  # not idle long enough yet
    assert third_count == 2
