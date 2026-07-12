"""Process-wide queue engine singletons.

Mirrors ``infrastructure.database.session``'s
initialize/get/dispose pattern. WP-2 imports ``get_event_bus()`` to bridge
engine events onto the single SSE endpoint and ``get_scheduler()`` to call
scheduler control methods from its own endpoints; neither function nor
anything they return depends on FastAPI or HTTP. ADR-0020 (WP-1) adds
``get_resource_manager()``/``get_gpu_resource_manager()`` so ``GET
/system/metrics`` can read the exact same instances gating the scheduler,
rather than constructing disconnected duplicates (which would also reset
their "warned once" log-dedup flags on every poll).
"""

from pathlib import Path

from backend.app.application.events import EventBus
from backend.app.application.queue.provider_idle_unloader import ProviderIdleUnloader
from backend.app.application.queue.resource_manager import (
    ResourceThresholds,
    StdlibResourceManager,
    TorchGpuResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.application.queue.scheduler import Scheduler
from backend.app.config import Settings
from backend.app.providers import default_provider_registry
from backend.app.workers.registry import default_stage_registry

_event_bus: EventBus | None = None
_scheduler: Scheduler | None = None
_resource_manager: StdlibResourceManager | None = None
_gpu_resource_manager: TorchGpuResourceManager | None = None


def initialize_queue_engine(settings: Settings) -> None:
    """Build the event bus and scheduler for this process.

    This only constructs the objects; it never starts the scheduler loop.
    "The queue starts only via the engine's own API surface" (WP-1
    brief) — whichever runtime assembles the live app decides when to
    call ``await get_scheduler().start()`` (WP-2).

    One ``ProviderRegistry`` is built here and threaded into both
    ``default_stage_registry()`` (which embeds its four provider
    instances inside the stage workers) and ``ProviderIdleUnloader``
    (ADR-0020) — the same registry instance, not two independently
    constructed ones, so calling ``shutdown()`` through the registry
    genuinely reaches the provider instance a stage worker holds.
    """
    global _event_bus, _scheduler, _resource_manager, _gpu_resource_manager

    event_bus = EventBus()
    resource_manager = StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=settings.queue_max_cpu_load_ratio,
            min_free_disk_bytes=settings.queue_min_free_disk_bytes,
            min_free_ram_bytes=settings.queue_min_free_ram_bytes,
        ),
        monitored_path=Path(settings.data_directory),
    )
    gpu_resource_manager = TorchGpuResourceManager(
        min_free_vram_bytes=settings.queue_min_free_vram_bytes,
    )
    provider_registry = default_provider_registry()
    provider_idle_unloader = ProviderIdleUnloader(
        provider_registry,
        idle_timeout_seconds=settings.queue_provider_idle_timeout_seconds,
    )
    scheduler = Scheduler(
        event_bus=event_bus,
        stage_registry=default_stage_registry(provider_registry),
        resource_manager=resource_manager,
        gpu_resource_manager=gpu_resource_manager,
        provider_idle_unloader=provider_idle_unloader,
        retry_policy=RetryPolicy(settings.queue_max_retries),
        ai_concurrency=settings.queue_ai_concurrency,
        render_concurrency=settings.queue_render_concurrency,
    )
    _event_bus = event_bus
    _scheduler = scheduler
    _resource_manager = resource_manager
    _gpu_resource_manager = gpu_resource_manager


def get_event_bus() -> EventBus:
    """Return the process-wide event bus WP-2 bridges onto SSE."""
    if _event_bus is None:
        raise RuntimeError("Queue engine has not been initialized")
    return _event_bus


def get_scheduler() -> Scheduler:
    """Return the process-wide scheduler."""
    if _scheduler is None:
        raise RuntimeError("Queue engine has not been initialized")
    return _scheduler


def get_resource_manager() -> StdlibResourceManager:
    """Return the process-wide CPU/RAM/disk resource manager (ADR-0020).

    Backs ``GET /system/metrics``'s CPU/RAM/disk figures via this same
    instance's read-only accessors — not a freshly constructed one, so
    its "warned once" log-dedup flags stay meaningful across polls.
    """
    if _resource_manager is None:
        raise RuntimeError("Queue engine has not been initialized")
    return _resource_manager


def get_gpu_resource_manager() -> TorchGpuResourceManager:
    """Return the process-wide GPU/VRAM resource manager (ADR-0020)."""
    if _gpu_resource_manager is None:
        raise RuntimeError("Queue engine has not been initialized")
    return _gpu_resource_manager


def dispose_queue_engine() -> None:
    """Drop the process-wide singletons (mirrors ``dispose_database``)."""
    global _event_bus, _scheduler, _resource_manager, _gpu_resource_manager
    _event_bus = None
    _scheduler = None
    _resource_manager = None
    _gpu_resource_manager = None
