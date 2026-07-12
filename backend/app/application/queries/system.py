"""System resource/queue/provider-latency read query (part 15, Monitoring;
ADR-0020).

Backs ``GET /system/metrics`` by composing already-existing pieces rather
than rebuilding them:

* CPU/RAM/disk: the process-wide ``StdlibResourceManager``'s read-only
  accessors (``app.application.queue.engine.get_resource_manager()``).
* GPU/VRAM: the process-wide ``TorchGpuResourceManager``'s
  ``vram_snapshot()`` (``get_gpu_resource_manager()``).
* Queue throughput: the existing ``get_queue_status()`` query, embedded
  verbatim, not duplicated.
* Provider latency: a rolling average over each provider-backed stage's
  most recent completed ``StageCheckpoint`` rows (judgment call, reported
  to the lead — see :func:`_provider_latencies`).
"""

from dataclasses import dataclass

from backend.app.application.queries.queue import QueueStatus, get_queue_status
from backend.app.application.queue.engine import (
    get_gpu_resource_manager,
    get_resource_manager,
)
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import SqliteJobRepository
from backend.app.infrastructure.database.session import session_scope
from backend.app.providers.registry import ProviderCategory, default_provider_registry

_SAMPLES_PER_STAGE = 5
"""How many of each stage's most recent completed checkpoints feed its
rolling average latency — small enough to reflect recent behavior (a
provider swap or a machine slowdown shows up within a handful of runs),
large enough to smooth out one-off outliers."""

_RECENT_CHECKPOINT_LIMIT = 500
"""Upper bound on checkpoints read per metrics request — a bounded recent
window, not a full-table scan (part 15, Monitoring is a live snapshot,
not a historical report)."""

# Provider latency is reported for every provider-backed stage (unlike
# ``ProviderIdleUnloader``, which deliberately excludes TRANSLATION —
# that exclusion is about *unloading*, not about *reading already-
# persisted timing data*, so it does not apply here).
_STAGE_PROVIDER_CATEGORY: dict[Stage, ProviderCategory] = {
    Stage.SPEECH_RECOGNITION: ProviderCategory.SPEECH,
    Stage.SPEAKER_DETECTION: ProviderCategory.DIARIZATION,
    Stage.TRANSLATION: ProviderCategory.TRANSLATION,
    Stage.TTS: ProviderCategory.TTS,
}


@dataclass(frozen=True, slots=True)
class ProviderLatency:
    """A provider-backed stage's rolling-average recent latency."""

    provider_id: str
    stage: str
    average_duration_ms: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class SystemMetrics:
    """The full ``GET /system/metrics`` snapshot (part 15, Monitoring)."""

    cpu_load_ratio: float | None
    ram_free_bytes: int | None
    disk_free_bytes: int
    disk_total_bytes: int
    gpu_available: bool
    vram_free_bytes: int | None
    vram_total_bytes: int | None
    queue: QueueStatus
    provider_latency: tuple[ProviderLatency, ...]


def get_system_metrics() -> SystemMetrics:
    """Build the part 15 Monitoring snapshot: CPU/GPU/VRAM/RAM/disk/queue/latency."""
    resource_manager = get_resource_manager()
    gpu_resource_manager = get_gpu_resource_manager()
    vram = gpu_resource_manager.vram_snapshot()
    return SystemMetrics(
        cpu_load_ratio=resource_manager.cpu_load_ratio(),
        ram_free_bytes=resource_manager.free_ram_bytes(),
        disk_free_bytes=resource_manager.free_disk_bytes(),
        disk_total_bytes=resource_manager.total_disk_bytes(),
        gpu_available=vram is not None,
        vram_free_bytes=vram.free_bytes if vram is not None else None,
        vram_total_bytes=vram.total_bytes if vram is not None else None,
        queue=get_queue_status(),
        provider_latency=_provider_latencies(),
    )


def _provider_latencies() -> tuple[ProviderLatency, ...]:
    """Derive a per-stage/provider latency figure from recent checkpoints.

    Judgment call (reported to the lead): ``StageCheckpoint`` persists
    ``duration_ms`` per completed stage but never the provider id itself
    (``StageResult.provider`` is computed but not threaded into the
    checkpoint row) — this project's registry wiring gives every
    provider-backed stage exactly one configured provider for the
    process's lifetime, so the currently-registered provider's id is
    used as a stand-in for "which provider produced this stage's recent
    timings." A rolling average over each stage's most recent
    ``_SAMPLES_PER_STAGE`` completed checkpoints (rather than the single
    most recent one) smooths over one-off slow runs while still
    reflecting recent behavior quickly.
    """
    with session_scope() as session:
        recent = SqliteJobRepository(session).list_recent_checkpoints(
            limit=_RECENT_CHECKPOINT_LIMIT
        )
    durations_by_stage: dict[str, list[int]] = {}
    for checkpoint in recent:
        if not checkpoint.completed or checkpoint.duration_ms is None:
            continue
        bucket = durations_by_stage.setdefault(checkpoint.stage, [])
        if len(bucket) < _SAMPLES_PER_STAGE:
            bucket.append(checkpoint.duration_ms)

    registry = default_provider_registry()
    latencies: list[ProviderLatency] = []
    for stage, category in _STAGE_PROVIDER_CATEGORY.items():
        durations = durations_by_stage.get(stage.value, [])
        if not durations:
            continue
        latencies.append(
            ProviderLatency(
                provider_id=registry.get(category).id,
                stage=stage.value,
                average_duration_ms=sum(durations) / len(durations),
                sample_count=len(durations),
            )
        )
    return tuple(latencies)
