"""Resource manager: gates scheduling on system resource thresholds.

Part 10, Resource Manager: "Monitor CPU, RAM, GPU, VRAM, Disk space. Delay
scheduling when thresholds are exceeded." Only the render pipeline slot is
gated on resources here: part 10's default execution is "one AI pipeline;
one render pipeline *when resources permit*" — the AI slot is bounded by
concurrency alone (judgment call — reported to the lead; see
``app.application.queue.scheduler``).

GPU/VRAM monitoring is deferred to the AI pipeline phases (TASKS.md, WP-1:
"GPU/VRAM monitoring deferred ... interface only"): ``GpuResourceManager``
is an interface with an always-permissive stub. CPU/RAM/disk use only the
standard library (no ``psutil``); see ``StdlibResourceManager`` for the
resulting platform limits.
"""

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ResourceThresholds:
    """Limits the stdlib resource manager enforces before starting a job."""

    max_cpu_load_ratio: float
    min_free_disk_bytes: int
    min_free_ram_bytes: int


@dataclass(frozen=True, slots=True)
class ResourceStatus:
    """Whether a pipeline may start now, and why not when it can't."""

    ok: bool
    reason: str | None = None


class ResourceManager(ABC):
    """Decides whether the render pipeline slot may be used right now."""

    @abstractmethod
    def check_render_capacity(self) -> ResourceStatus:
        """Return whether there is headroom to start a render-pipeline job."""


def _first_existing_ancestor(path: Path) -> Path:
    """Walk up from ``path`` to the first directory that actually exists.

    Settings' ``data_directory`` may not exist yet the first time the
    engine initializes (part 19's schema creates it lazily); disk usage
    still needs a real, existing path to query.
    """
    candidate = path.resolve()
    while not candidate.exists():
        parent = candidate.parent
        if parent == candidate:
            return Path(candidate.anchor or "/")
        candidate = parent
    return candidate


class StdlibResourceManager(ResourceManager):
    """A minimal CPU/RAM/disk resource manager using only the standard library.

    Limits:

    * CPU: ``os.getloadavg`` is POSIX-only. On platforms without it (for
      example Windows) the CPU check is always permissive and logs a
      warning once.
    * RAM: the standard library has no portable "available memory" query.
      ``os.sysconf`` exposes it on POSIX (``SC_AVPHYS_PAGES`` *
      ``SC_PAGE_SIZE``); elsewhere the RAM check is always permissive and
      logs a warning once.
    * Disk: ``shutil.disk_usage`` is cross-platform and always enforced.

    An unenforceable metric is deliberately permissive rather than
    blocking the render pipeline outright.
    """

    def __init__(self, thresholds: ResourceThresholds, monitored_path: Path) -> None:
        self._thresholds = thresholds
        self._monitored_path = _first_existing_ancestor(monitored_path)
        self._warned_cpu_unavailable = False
        self._warned_ram_unavailable = False

    def check_render_capacity(self) -> ResourceStatus:
        """Check disk, then CPU load, then RAM; return the first failure."""
        for check in (self._check_disk, self._check_cpu, self._check_ram):
            status = check()
            if not status.ok:
                return status
        return ResourceStatus(ok=True)

    def _check_disk(self) -> ResourceStatus:
        free_bytes = disk_usage(self._monitored_path).free
        if free_bytes < self._thresholds.min_free_disk_bytes:
            return ResourceStatus(
                ok=False,
                reason=(
                    f"free disk {free_bytes}B below threshold "
                    f"{self._thresholds.min_free_disk_bytes}B"
                ),
            )
        return ResourceStatus(ok=True)

    def _check_cpu(self) -> ResourceStatus:
        getloadavg = getattr(os, "getloadavg", None)
        if getloadavg is None:
            if not self._warned_cpu_unavailable:
                LOGGER.warning(
                    "CPU load average is unavailable on this platform; the "
                    "render pipeline resource check is always permissive"
                )
                self._warned_cpu_unavailable = True
            return ResourceStatus(ok=True)
        cpu_count = os.cpu_count() or 1
        load_ratio = getloadavg()[0] / cpu_count
        if load_ratio > self._thresholds.max_cpu_load_ratio:
            return ResourceStatus(
                ok=False,
                reason=(
                    f"CPU load ratio {load_ratio:.2f} above threshold "
                    f"{self._thresholds.max_cpu_load_ratio:.2f}"
                ),
            )
        return ResourceStatus(ok=True)

    def _check_ram(self) -> ResourceStatus:
        sysconf_names: dict[str, int] = getattr(os, "sysconf_names", {})
        sysconf = getattr(os, "sysconf", None)
        if (
            sysconf is None
            or "SC_AVPHYS_PAGES" not in sysconf_names
            or "SC_PAGE_SIZE" not in sysconf_names
        ):
            if not self._warned_ram_unavailable:
                LOGGER.warning(
                    "Available RAM is unavailable on this platform; the "
                    "render pipeline resource check is always permissive"
                )
                self._warned_ram_unavailable = True
            return ResourceStatus(ok=True)
        free_bytes = sysconf("SC_AVPHYS_PAGES") * sysconf("SC_PAGE_SIZE")
        if free_bytes < self._thresholds.min_free_ram_bytes:
            return ResourceStatus(
                ok=False,
                reason=(
                    f"free RAM {free_bytes}B below threshold "
                    f"{self._thresholds.min_free_ram_bytes}B"
                ),
            )
        return ResourceStatus(ok=True)


class GpuResourceManager(ABC):
    """GPU/VRAM monitoring interface, deferred to the AI pipeline phases."""

    @abstractmethod
    def has_capacity(self) -> bool:
        """Return whether the GPU has headroom for another job."""


class AlwaysAvailableGpuResourceManager(GpuResourceManager):
    """Always-permissive stub; real GPU/VRAM monitoring arrives with the
    AI pipeline phases (TASKS.md, WP-1: "GPU/VRAM monitoring deferred").
    """

    def has_capacity(self) -> bool:
        """Always report capacity: GPU monitoring is not implemented yet."""
        return True
