"""Resource manager: gates scheduling on system resource thresholds.

Part 10, Resource Manager: "Monitor CPU, RAM, GPU, VRAM, Disk space. Delay
scheduling when thresholds are exceeded." Both pipeline slots are gated
here as of ADR-0020: the render slot on CPU/RAM/disk (``StdlibResourceManager``)
plus GPU/VRAM (``TorchGpuResourceManager``, both NVENC rendering and every
AI-stage provider compete for the same physical GPU's VRAM); the AI slot
on GPU/VRAM alone (CPU/RAM/disk headroom was never part 10's stated gate
for the AI slot, and stays that way — see ``app.application.queue.scheduler``
for the exact composition).

CPU/RAM/disk use only the standard library (no ``psutil``); GPU/VRAM uses
``torch.cuda.mem_get_info()`` (``torch`` is already installed transitively
via ``pyannote.audio`` — ADR-0020 rejected a new dependency like
``pynvml`` for this). Every metric that is unenforceable on a given
platform/environment (no ``os.getloadavg``, no POSIX RAM sysconf keys, no
``torch``, no CUDA-capable GPU) is deliberately permissive rather than
blocking scheduling outright, logging a warning exactly once per manager
instance.
"""

import logging
import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage
from typing import Protocol, cast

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
    blocking the render pipeline outright. The read-only ``*_bytes()``/
    ``cpu_load_ratio()`` accessors below back ``GET /system/metrics``
    (ADR-0020) with the exact same primitives the render-capacity check
    uses, rather than duplicating them.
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

    # -- read-only accessors (``GET /system/metrics``, ADR-0020) ----------

    def free_disk_bytes(self) -> int:
        """Return free bytes on the monitored disk (always enforceable)."""
        return disk_usage(self._monitored_path).free

    def total_disk_bytes(self) -> int:
        """Return total bytes on the monitored disk (always enforceable)."""
        return disk_usage(self._monitored_path).total

    def cpu_load_ratio(self) -> float | None:
        """Return the current 1-minute load ratio, or ``None`` if unavailable."""
        getloadavg: Callable[[], tuple[float, float, float]] | None = getattr(
            os, "getloadavg", None
        )
        if getloadavg is None:
            self._warn_cpu_unavailable()
            return None
        cpu_count = os.cpu_count() or 1
        return float(getloadavg()[0]) / cpu_count

    def free_ram_bytes(self) -> int | None:
        """Return free RAM bytes, or ``None`` when unenforceable on this platform."""
        sysconf_names: dict[str, int] = getattr(os, "sysconf_names", {})
        sysconf: Callable[[str], int] | None = getattr(os, "sysconf", None)
        if (
            sysconf is None
            or "SC_AVPHYS_PAGES" not in sysconf_names
            or "SC_PAGE_SIZE" not in sysconf_names
        ):
            self._warn_ram_unavailable()
            return None
        return int(sysconf("SC_AVPHYS_PAGES")) * int(sysconf("SC_PAGE_SIZE"))

    # -- internal checks ----------------------------------------------------

    def _check_disk(self) -> ResourceStatus:
        free_bytes = self.free_disk_bytes()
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
        load_ratio = self.cpu_load_ratio()
        if load_ratio is None:
            return ResourceStatus(ok=True)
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
        free_bytes = self.free_ram_bytes()
        if free_bytes is None:
            return ResourceStatus(ok=True)
        if free_bytes < self._thresholds.min_free_ram_bytes:
            return ResourceStatus(
                ok=False,
                reason=(
                    f"free RAM {free_bytes}B below threshold "
                    f"{self._thresholds.min_free_ram_bytes}B"
                ),
            )
        return ResourceStatus(ok=True)

    def _warn_cpu_unavailable(self) -> None:
        if not self._warned_cpu_unavailable:
            LOGGER.warning(
                "CPU load average is unavailable on this platform; the "
                "render pipeline resource check is always permissive"
            )
            self._warned_cpu_unavailable = True

    def _warn_ram_unavailable(self) -> None:
        if not self._warned_ram_unavailable:
            LOGGER.warning(
                "Available RAM is unavailable on this platform; the "
                "render pipeline resource check is always permissive"
            )
            self._warned_ram_unavailable = True


class GpuResourceManager(ABC):
    """GPU/VRAM monitoring interface gating both pipeline slots (ADR-0020)."""

    @abstractmethod
    def has_capacity(self) -> bool:
        """Return whether the GPU has headroom for another job."""


class AlwaysAvailableGpuResourceManager(GpuResourceManager):
    """Always-permissive stub.

    Kept as the ``Scheduler``'s own permissive default (existing tests
    that construct a ``Scheduler`` without an explicit
    ``gpu_resource_manager`` keep their pre-ADR-0020 behavior unchanged);
    production wiring (``app.application.queue.engine``) always supplies
    a real :class:`TorchGpuResourceManager` instead.
    """

    def has_capacity(self) -> bool:
        """Always report capacity: no GPU gating at all."""
        return True


@dataclass(frozen=True, slots=True)
class VramSnapshot:
    """A point-in-time VRAM reading for the current CUDA device."""

    free_bytes: int
    total_bytes: int


class _CudaLike(Protocol):
    """The slice of ``torch.cuda`` this manager reads."""

    def is_available(self) -> bool: ...

    def mem_get_info(self) -> tuple[int, int]: ...


class _TorchLike(Protocol):
    """The slice of the ``torch`` module this manager reads.

    ``cuda`` is declared as a read-only property (not a plain attribute)
    deliberately: mypy's Protocol structural matching requires invariant
    (exact) typing for mutable attribute members, which would otherwise
    reject any test double whose own ``cuda`` is typed as a concrete
    subtype of ``_CudaLike`` rather than the protocol itself. A read-only
    property only needs covariant (read) compatibility.
    """

    @property
    def cuda(self) -> _CudaLike: ...


TorchFactory = Callable[[], _TorchLike]
"""Returns the ``torch`` module (or a test double). May raise (e.g.
``ImportError`` when ``torch`` is not installed) — treated identically to
"no GPU available" by the caller."""


def _default_torch_factory() -> _TorchLike:
    """Import the real ``torch`` module (heavy; deferred to first real use).

    ``torch`` is already an installed transitive dependency (via
    ``pyannote.audio``, ADR-0020) — not added to ``pyproject.toml``
    directly. If it is ever missing (a minimal install, a broken CUDA
    driver stack, ...) the caller treats the resulting exception exactly
    like "no GPU available": permissive, warned once.

    The ``cast`` below is a typing-only step: mypy does not structurally
    check an imported *module* object against a ``Protocol`` the way it
    does a class instance, even though the real ``torch`` module (with
    its own ``cuda.is_available``/``cuda.mem_get_info``) satisfies
    ``_TorchLike`` at runtime.
    """
    import torch

    return cast(_TorchLike, torch)


class TorchGpuResourceManager(GpuResourceManager):
    """Real GPU/VRAM headroom check via ``torch.cuda.mem_get_info()`` (ADR-0020).

    Permissive whenever CUDA (or ``torch`` itself) is unavailable —
    mirrors ``StdlibResourceManager``'s posture for CPU/RAM checks that
    are unenforceable on some platforms: a machine with no NVIDIA GPU
    must never be blocked from scheduling jobs by a metric it cannot
    report. ``torch.cuda.mem_get_info()`` reports free/total bytes for
    the current CUDA device, device-wide (not KhmerDub-Studio-specific) —
    the same whole-machine-visibility posture ``StdlibResourceManager``'s
    CPU/RAM checks already have (ADR-0020 Risks).
    """

    def __init__(
        self,
        *,
        min_free_vram_bytes: int,
        torch_factory: TorchFactory = _default_torch_factory,
    ) -> None:
        self._min_free_vram_bytes = min_free_vram_bytes
        self._torch_factory = torch_factory
        self._warned_unavailable = False

    def has_capacity(self) -> bool:
        """Return whether the current CUDA device has enough free VRAM."""
        snapshot = self._read_vram()
        if snapshot is None:
            return True
        return snapshot.free_bytes >= self._min_free_vram_bytes

    def vram_snapshot(self) -> VramSnapshot | None:
        """Return the current free/total VRAM, or ``None`` when unavailable.

        Backs ``GET /system/metrics`` (ADR-0020) with the same read used
        for scheduling, rather than a second query mechanism.
        """
        return self._read_vram()

    def _read_vram(self) -> VramSnapshot | None:
        try:
            torch_module = self._torch_factory()
            if not torch_module.cuda.is_available():
                self._warn_once("no CUDA-capable GPU is available")
                return None
            free_bytes, total_bytes = torch_module.cuda.mem_get_info()
        except Exception as error:  # torch missing, driver issue, etc.
            self._warn_once(f"GPU/VRAM query failed: {error}")
            return None
        return VramSnapshot(free_bytes=free_bytes, total_bytes=total_bytes)

    def _warn_once(self, reason: str) -> None:
        if not self._warned_unavailable:
            LOGGER.warning(
                "GPU/VRAM monitoring unavailable (%s); the GPU resource "
                "check is always permissive",
                reason,
            )
            self._warned_unavailable = True
