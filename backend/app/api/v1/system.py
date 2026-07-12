"""Backend system information and metrics endpoints (part 15, Monitoring;
ADR-0020).
"""

import platform
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.app.api.schemas import SuccessResponse
from backend.app.application.queries import system as system_queries
from backend.app.config import Settings, get_settings

router = APIRouter(tags=["system"])


class SystemData(BaseModel):
    """Runtime information describing the backend process."""

    name: str
    version: str
    environment: str
    python_version: str
    platform: str


@router.get(
    "/system",
    response_model=SuccessResponse[SystemData],
    summary="Report backend runtime information",
)
def system_info(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuccessResponse[SystemData]:
    """Return backend identity and runtime environment details."""
    data = SystemData(
        name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        python_version=platform.python_version(),
        platform=platform.platform(),
    )
    return SuccessResponse(data=data)


class ProviderLatencyData(BaseModel):
    """A provider-backed stage's rolling-average recent latency."""

    provider_id: str
    stage: str
    average_duration_ms: float
    sample_count: int


class SystemMetricsData(BaseModel):
    """CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency snapshot."""

    cpu_load_ratio: float | None
    ram_free_bytes: int | None
    disk_free_bytes: int
    disk_total_bytes: int
    gpu_available: bool
    vram_free_bytes: int | None
    vram_total_bytes: int | None
    queue_counts_by_status: dict[str, int]
    queue_running_job_ids: dict[str, list[UUID]]
    queue_waiting_count: int
    provider_latency: list[ProviderLatencyData]


def _to_metrics_data(snapshot: system_queries.SystemMetrics) -> SystemMetricsData:
    """Map a system-metrics snapshot to its API representation."""
    return SystemMetricsData(
        cpu_load_ratio=snapshot.cpu_load_ratio,
        ram_free_bytes=snapshot.ram_free_bytes,
        disk_free_bytes=snapshot.disk_free_bytes,
        disk_total_bytes=snapshot.disk_total_bytes,
        gpu_available=snapshot.gpu_available,
        vram_free_bytes=snapshot.vram_free_bytes,
        vram_total_bytes=snapshot.vram_total_bytes,
        queue_counts_by_status=snapshot.queue.counts_by_status,
        queue_running_job_ids={
            kind: list(ids) for kind, ids in snapshot.queue.running_job_ids.items()
        },
        queue_waiting_count=snapshot.queue.waiting_count,
        provider_latency=[
            ProviderLatencyData(
                provider_id=item.provider_id,
                stage=item.stage,
                average_duration_ms=item.average_duration_ms,
                sample_count=item.sample_count,
            )
            for item in snapshot.provider_latency
        ],
    )


@router.get(
    "/system/metrics",
    response_model=SuccessResponse[SystemMetricsData],
    summary="Report CPU/GPU/VRAM/RAM/disk/queue-throughput/provider-latency metrics",
)
def system_metrics() -> SuccessResponse[SystemMetricsData]:
    """Return the part 15 Monitoring snapshot (ADR-0020).

    Read-only, no side effects: CPU/RAM/disk and GPU/VRAM are read via
    the process-wide resource managers the scheduler itself uses, queue
    throughput reuses ``GET /queue/status``'s own query, and provider
    latency is derived from already-persisted stage checkpoints.
    """
    return SuccessResponse(data=_to_metrics_data(system_queries.get_system_metrics()))
