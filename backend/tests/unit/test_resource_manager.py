"""Stdlib and GPU resource manager tests (part 10, Resource Manager; ADR-0020)."""

import logging
import os
from pathlib import Path

import pytest

from backend.app.application.queue.resource_manager import (
    AlwaysAvailableGpuResourceManager,
    ResourceThresholds,
    StdlibResourceManager,
    TorchGpuResourceManager,
)


def _manager(tmp_path: Path, **overrides: float | int) -> StdlibResourceManager:
    thresholds = ResourceThresholds(
        max_cpu_load_ratio=overrides.get("max_cpu_load_ratio", 0.9),
        min_free_disk_bytes=overrides.get("min_free_disk_bytes", 0),
        min_free_ram_bytes=overrides.get("min_free_ram_bytes", 0),
    )
    return StdlibResourceManager(thresholds, monitored_path=tmp_path)


def test_render_capacity_ok_when_every_threshold_is_permissive(tmp_path: Path) -> None:
    """Zero-valued thresholds never block scheduling."""
    manager = _manager(tmp_path)

    status = manager.check_render_capacity()

    assert status.ok is True
    assert status.reason is None


def test_disk_threshold_blocks_when_free_space_is_insufficient(tmp_path: Path) -> None:
    """An unreasonably high disk threshold reports insufficient capacity."""
    manager = _manager(tmp_path, min_free_disk_bytes=2**63 - 1)

    status = manager.check_render_capacity()

    assert status.ok is False
    assert status.reason is not None
    assert "disk" in status.reason


def test_cpu_threshold_blocks_when_load_ratio_is_exceeded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A load average far above the threshold reports insufficient capacity."""
    monkeypatch.setattr(os, "getloadavg", lambda: (999.0, 999.0, 999.0), raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    manager = _manager(tmp_path, max_cpu_load_ratio=0.5)

    status = manager.check_render_capacity()

    assert status.ok is False
    assert status.reason is not None
    assert "CPU" in status.reason


def test_cpu_check_is_permissive_when_getloadavg_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Platforms without ``os.getloadavg`` (e.g. Windows) never block on CPU."""
    monkeypatch.delattr(os, "getloadavg", raising=False)
    manager = _manager(tmp_path, max_cpu_load_ratio=0.0)

    status = manager.check_render_capacity()

    assert status.ok is True


def test_ram_check_is_permissive_when_sysconf_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Platforms without the POSIX RAM sysconf keys never block on RAM."""
    monkeypatch.delattr(os, "sysconf_names", raising=False)
    monkeypatch.delattr(os, "sysconf", raising=False)
    manager = _manager(tmp_path, min_free_ram_bytes=2**63 - 1)

    status = manager.check_render_capacity()

    assert status.ok is True


def test_ram_threshold_blocks_when_available_memory_is_insufficient(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unreasonably high RAM threshold reports insufficient capacity."""
    monkeypatch.setattr(
        os, "sysconf_names", {"SC_AVPHYS_PAGES": 1, "SC_PAGE_SIZE": 2}, raising=False
    )
    monkeypatch.setattr(
        os,
        "sysconf",
        lambda name: 1000 if name == "SC_AVPHYS_PAGES" else 4096,
        raising=False,
    )
    manager = _manager(tmp_path, min_free_ram_bytes=2**63 - 1)

    status = manager.check_render_capacity()

    assert status.ok is False
    assert status.reason is not None
    assert "RAM" in status.reason


def test_monitored_path_walks_up_to_an_existing_ancestor(tmp_path: Path) -> None:
    """A not-yet-created directory still yields a usable disk check."""
    missing = tmp_path / "does" / "not" / "exist" / "yet"
    manager = _manager(missing)

    status = manager.check_render_capacity()

    assert status.ok is True


def test_read_only_accessors_back_the_same_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ``GET /system/metrics`` accessors reuse the render-capacity primitives."""
    monkeypatch.setattr(os, "getloadavg", lambda: (1.0, 1.0, 1.0), raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    monkeypatch.setattr(
        os, "sysconf_names", {"SC_AVPHYS_PAGES": 1, "SC_PAGE_SIZE": 2}, raising=False
    )
    monkeypatch.setattr(
        os,
        "sysconf",
        lambda name: 1000 if name == "SC_AVPHYS_PAGES" else 4096,
        raising=False,
    )
    manager = _manager(tmp_path)

    assert manager.cpu_load_ratio() == pytest.approx(0.25)
    assert manager.free_ram_bytes() == 1000 * 4096
    assert manager.free_disk_bytes() >= 0
    assert manager.total_disk_bytes() >= manager.free_disk_bytes()


def test_cpu_and_ram_accessors_are_permissive_and_warn_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The read-only accessors return ``None`` (not raise) when unenforceable."""
    monkeypatch.delattr(os, "getloadavg", raising=False)
    monkeypatch.delattr(os, "sysconf_names", raising=False)
    monkeypatch.delattr(os, "sysconf", raising=False)
    manager = _manager(tmp_path)

    with caplog.at_level(logging.WARNING):
        assert manager.cpu_load_ratio() is None
        assert manager.cpu_load_ratio() is None
        assert manager.free_ram_bytes() is None
        assert manager.free_ram_bytes() is None

    cpu_warnings = [r for r in caplog.records if "CPU load average" in r.message]
    ram_warnings = [r for r in caplog.records if "Available RAM" in r.message]
    assert len(cpu_warnings) == 1
    assert len(ram_warnings) == 1


# -- GpuResourceManager / TorchGpuResourceManager (ADR-0020) --------------


def test_always_available_gpu_resource_manager_always_reports_capacity() -> None:
    """The permissive stub (the ``Scheduler``'s own default) never blocks."""
    assert AlwaysAvailableGpuResourceManager().has_capacity() is True


class _FakeCuda:
    """A minimal ``torch.cuda``-shaped test double."""

    def __init__(
        self,
        *,
        available: bool,
        free_bytes: int = 0,
        total_bytes: int = 0,
        raise_on_mem_get_info: Exception | None = None,
    ) -> None:
        self._available = available
        self._free_bytes = free_bytes
        self._total_bytes = total_bytes
        self._raise_on_mem_get_info = raise_on_mem_get_info

    def is_available(self) -> bool:
        return self._available

    def mem_get_info(self) -> tuple[int, int]:
        if self._raise_on_mem_get_info is not None:
            raise self._raise_on_mem_get_info
        return self._free_bytes, self._total_bytes


class _FakeTorch:
    """A minimal ``torch``-module-shaped test double."""

    def __init__(self, cuda: _FakeCuda) -> None:
        self.cuda = cuda


def test_gpu_manager_permissive_and_warns_once_when_cuda_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """No CUDA-capable GPU: permissive, warned exactly once across many calls."""
    fake_torch = _FakeTorch(_FakeCuda(available=False))
    manager = TorchGpuResourceManager(
        min_free_vram_bytes=1, torch_factory=lambda: fake_torch
    )

    with caplog.at_level(logging.WARNING):
        assert manager.has_capacity() is True
        assert manager.has_capacity() is True
        assert manager.vram_snapshot() is None

    warnings = [
        r for r in caplog.records if "GPU/VRAM monitoring unavailable" in r.message
    ]
    assert len(warnings) == 1


def test_gpu_manager_permissive_when_torch_import_fails(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``torch`` itself unavailable (e.g. not installed): permissive, warned once."""

    def _raise_import_error() -> None:
        raise ImportError("no module named torch")

    manager = TorchGpuResourceManager(
        min_free_vram_bytes=1, torch_factory=_raise_import_error  # type: ignore[arg-type]
    )

    with caplog.at_level(logging.WARNING):
        assert manager.has_capacity() is True

    assert any(
        "GPU/VRAM monitoring unavailable" in r.message for r in caplog.records
    )


def test_gpu_manager_denies_capacity_below_threshold() -> None:
    """Free VRAM below the configured minimum denies capacity."""
    fake_torch = _FakeTorch(
        _FakeCuda(available=True, free_bytes=100, total_bytes=1_000)
    )
    manager = TorchGpuResourceManager(
        min_free_vram_bytes=1_000, torch_factory=lambda: fake_torch
    )

    assert manager.has_capacity() is False
    snapshot = manager.vram_snapshot()
    assert snapshot is not None
    assert snapshot.free_bytes == 100
    assert snapshot.total_bytes == 1_000


def test_gpu_manager_allows_capacity_above_threshold() -> None:
    """Free VRAM at/above the configured minimum allows capacity."""
    fake_torch = _FakeTorch(
        _FakeCuda(available=True, free_bytes=2_000, total_bytes=8_000)
    )
    manager = TorchGpuResourceManager(
        min_free_vram_bytes=1_000, torch_factory=lambda: fake_torch
    )

    assert manager.has_capacity() is True


def test_gpu_manager_permissive_when_mem_get_info_raises() -> None:
    """A driver-level failure from ``mem_get_info()`` degrades permissively."""
    fake_torch = _FakeTorch(
        _FakeCuda(available=True, raise_on_mem_get_info=RuntimeError("driver error"))
    )
    manager = TorchGpuResourceManager(
        min_free_vram_bytes=1, torch_factory=lambda: fake_torch
    )

    assert manager.has_capacity() is True


# -- real hardware: this dev machine has a genuine CUDA GPU (ADR-0020) -----

try:
    import torch as _real_torch

    _CUDA_AVAILABLE = _real_torch.cuda.is_available()
except ImportError:  # pragma: no cover - torch is always installed here
    _CUDA_AVAILABLE = False


@pytest.mark.skipif(not _CUDA_AVAILABLE, reason="no CUDA-capable GPU on this machine")
def test_real_torch_gpu_manager_reports_capacity_with_a_low_threshold() -> None:
    """The real ``torch.cuda.mem_get_info()`` path, exercised for real (ADR-0020)."""
    manager = TorchGpuResourceManager(min_free_vram_bytes=0)

    assert manager.has_capacity() is True
    snapshot = manager.vram_snapshot()
    assert snapshot is not None
    assert snapshot.free_bytes >= 0
    assert snapshot.total_bytes > snapshot.free_bytes >= 0


@pytest.mark.skipif(not _CUDA_AVAILABLE, reason="no CUDA-capable GPU on this machine")
def test_real_torch_gpu_manager_denies_capacity_with_an_impossible_threshold() -> None:
    """The real GPU genuinely cannot satisfy an unreasonably high threshold."""
    manager = TorchGpuResourceManager(min_free_vram_bytes=2**63 - 1)

    assert manager.has_capacity() is False
