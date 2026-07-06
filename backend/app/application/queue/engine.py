"""Process-wide queue engine singletons.

Mirrors ``infrastructure.database.session``'s
initialize/get/dispose pattern. WP-2 imports ``get_event_bus()`` to bridge
engine events onto the single SSE endpoint and ``get_scheduler()`` to call
scheduler control methods from its own endpoints; neither function nor
anything they return depends on FastAPI or HTTP.
"""

from pathlib import Path

from backend.app.application.events import EventBus
from backend.app.application.queue.resource_manager import (
    ResourceThresholds,
    StdlibResourceManager,
)
from backend.app.application.queue.retry_policy import RetryPolicy
from backend.app.application.queue.scheduler import Scheduler
from backend.app.config import Settings
from backend.app.workers.registry import default_stage_registry

_event_bus: EventBus | None = None
_scheduler: Scheduler | None = None


def initialize_queue_engine(settings: Settings) -> None:
    """Build the event bus and scheduler for this process.

    This only constructs the objects; it never starts the scheduler loop.
    "The queue starts only via the engine's own API surface" (WP-1
    brief) — whichever runtime assembles the live app decides when to
    call ``await get_scheduler().start()`` (WP-2).
    """
    global _event_bus, _scheduler

    event_bus = EventBus()
    resource_manager = StdlibResourceManager(
        ResourceThresholds(
            max_cpu_load_ratio=settings.queue_max_cpu_load_ratio,
            min_free_disk_bytes=settings.queue_min_free_disk_bytes,
            min_free_ram_bytes=settings.queue_min_free_ram_bytes,
        ),
        monitored_path=Path(settings.data_directory),
    )
    scheduler = Scheduler(
        event_bus=event_bus,
        stage_registry=default_stage_registry(),
        resource_manager=resource_manager,
        retry_policy=RetryPolicy(settings.queue_max_retries),
        ai_concurrency=settings.queue_ai_concurrency,
        render_concurrency=settings.queue_render_concurrency,
    )
    _event_bus = event_bus
    _scheduler = scheduler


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


def dispose_queue_engine() -> None:
    """Drop the process-wide singletons (mirrors ``dispose_database``)."""
    global _event_bus, _scheduler
    _event_bus = None
    _scheduler = None
