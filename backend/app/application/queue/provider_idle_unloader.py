"""Idle-timeout provider unloading (ADR-0020 WP-1).

Every provider already correctly implements ``shutdown()`` (frees its
model — e.g. ``FasterWhisperProvider`` sets ``self._model = None`` plus a
"released" log line), but nothing ever called it outside tests before
this phase: once a provider's model is lazily loaded on first use, it
stays resident in memory/VRAM for the rest of the backend process's
lifetime. This module closes that gap without paying an eager per-job
reload cost (ADR-0020 Alternatives explicitly rejects unloading after
every single job: a cold model load is multi-second-to-tens-of-seconds).

Tracks each provider category's last-activity timestamp — updated by the
scheduler around every stage run (the natural activity signal,
``Scheduler._run_stages``) — and releases a category's provider once it
has gone a configurable idle window with *no stage currently running*
for it. A category with a stage actively executing is never unloaded
regardless of how long that single stage has been running (tracked via
an active-count, not just a timestamp) — a translation stage processing
many segments in one long call must not have its own provider pulled out
from under it mid-run.

Judgment call (reported to the lead): ``ProviderCategory.TRANSLATION``
(Ollama) is deliberately excluded from the tracked categories. Verified
directly: ``OllamaTranslationProvider`` holds no in-process model at all
(Ollama loads and manages the model entirely server-side, per that
provider's own docstring) and its ``shutdown()`` only closes its
``httpx.AsyncClient`` — but its ``initialize()`` is a documented true
no-op that never rebuilds the client. Calling ``shutdown()`` on it here
would therefore permanently break translation after the first idle
timeout (confirmed directly: a closed ``httpx.AsyncClient`` raises
``RuntimeError: Cannot send a request, as the client has been closed.``
on every subsequent call, with no reload path). Speech
(Faster-Whisper), Diarization (Pyannote), and TTS (MMS-TTS) all null out
their in-process model/pipeline in ``shutdown()`` and fully reconstruct
it via their own already-idempotent lazy-load path on next use — the
sound half of this mechanism.
"""

import logging
import time

from backend.app.domain.value_objects.stage import Stage
from backend.app.providers.registry import ProviderCategory, ProviderRegistry

LOGGER = logging.getLogger(__name__)

# Only categories whose provider holds an in-process, VRAM/RAM-resident
# model are tracked (see module docstring for why TRANSLATION/Ollama is
# excluded). The remaining five stages (validate/extract_audio/
# audio_alignment/rendering/export) use no ``ProviderRegistry`` category
# at all and are simply absent from this mapping.
STAGE_PROVIDER_CATEGORY: dict[Stage, ProviderCategory] = {
    Stage.SPEECH_RECOGNITION: ProviderCategory.SPEECH,
    Stage.SPEAKER_DETECTION: ProviderCategory.DIARIZATION,
    Stage.TTS: ProviderCategory.TTS,
}


class ProviderIdleUnloader:
    """Releases a category's provider model after genuine idle time.

    ``mark_started``/``mark_finished`` are called by the scheduler around
    every stage execution; ``unload_idle`` is polled periodically by the
    scheduler's own run loop (no separate background process — one
    source of truth for "is a stage running right now").
    """

    def __init__(
        self,
        provider_registry: ProviderRegistry,
        *,
        idle_timeout_seconds: float,
    ) -> None:
        self._registry = provider_registry
        self._idle_timeout_seconds = idle_timeout_seconds
        self._last_activity: dict[ProviderCategory, float] = {}
        self._active_count: dict[ProviderCategory, int] = {}

    def mark_started(self, stage: Stage, *, now: float | None = None) -> None:
        """Record that ``stage``'s provider category has begun running."""
        category = STAGE_PROVIDER_CATEGORY.get(stage)
        if category is None:
            return
        self._active_count[category] = self._active_count.get(category, 0) + 1
        self._last_activity[category] = now if now is not None else time.monotonic()

    def mark_finished(self, stage: Stage, *, now: float | None = None) -> None:
        """Record that ``stage``'s provider category has stopped running."""
        category = STAGE_PROVIDER_CATEGORY.get(stage)
        if category is None:
            return
        self._active_count[category] = max(0, self._active_count.get(category, 0) - 1)
        self._last_activity[category] = now if now is not None else time.monotonic()

    async def unload_idle(self, *, now: float | None = None) -> None:
        """Shut down any tracked category idle longer than the configured window.

        A category with a stage currently executing (``active_count >
        0``) is always skipped, no matter how long its last recorded
        activity timestamp is in the past — a long-running single stage
        must never have its own provider unloaded mid-run.
        """
        current = now if now is not None else time.monotonic()
        for category, last_active in list(self._last_activity.items()):
            if self._active_count.get(category, 0) > 0:
                continue
            idle_seconds = current - last_active
            if idle_seconds < self._idle_timeout_seconds:
                continue
            provider = self._registry.get(category)
            await provider.shutdown()
            # Push the clock forward so a still-idle category doesn't fire
            # shutdown() again on every subsequent poll tick.
            self._last_activity[category] = current
            LOGGER.info(
                "Provider idle-unloaded: category=%s idle_seconds=%.1f",
                category.value,
                idle_seconds,
            )
