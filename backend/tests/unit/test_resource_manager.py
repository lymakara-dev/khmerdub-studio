"""Stdlib resource manager tests (part 10, Resource Manager)."""

import os
from pathlib import Path

import pytest

from backend.app.application.queue.resource_manager import (
    ResourceThresholds,
    StdlibResourceManager,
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
