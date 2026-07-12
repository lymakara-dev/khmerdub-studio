"""System endpoint contract tests."""

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.job import Job, StageCheckpoint
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.main import create_app


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id."""
    source_path = tmp_path / "episode.mp4"
    source_path.write_bytes(b"not-real-media")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path=str(source_path),
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def test_system_endpoint_reports_runtime_information(settings: Settings) -> None:
    """System endpoint returns backend identity in the success contract."""

    async def request_system() -> tuple[int, dict[str, Any], str | None]:
        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=transport, base_url="http://testserver") as client,
        ):
            response = await client.get("/api/v1/system")
        return (
            response.status_code,
            response.json(),
            response.headers.get("x-request-id"),
        )

    status_code, payload, request_id = asyncio.run(request_system())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert data["name"] == settings.app_name
    assert data["version"] == settings.app_version
    assert data["environment"] == "test"
    assert data["python_version"]
    assert data["platform"]
    assert request_id


def test_system_metrics_endpoint_reports_full_snapshot(settings: Settings) -> None:
    """GET /system/metrics returns the part 15 Monitoring snapshot (ADR-0020).

    Serves the real app with a live queue engine (mirrors
    ``test_queue_api.py``'s ``_client`` pattern) so the resource-manager
    figures come from the same process-wide instances the scheduler
    itself gates on, not a stand-in.
    """

    async def request_metrics() -> tuple[int, dict[str, Any]]:
        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=transport, base_url="http://testserver") as client,
        ):
            response = await client.get("/api/v1/system/metrics")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(request_metrics())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]

    # CPU/RAM: either a real reading or None on an unenforceable platform
    # (StdlibResourceManager's own permissive posture) -- never missing.
    assert "cpu_load_ratio" in data
    assert "ram_free_bytes" in data

    # Disk: always enforceable (shutil.disk_usage is cross-platform).
    assert data["disk_total_bytes"] >= data["disk_free_bytes"] >= 0

    # GPU/VRAM: gpu_available is always a bool; the byte fields are only
    # populated when a real CUDA device answered.
    assert isinstance(data["gpu_available"], bool)
    if data["gpu_available"]:
        assert data["vram_total_bytes"] >= data["vram_free_bytes"] >= 0
    else:
        assert data["vram_free_bytes"] is None
        assert data["vram_total_bytes"] is None

    # Queue throughput: no jobs seeded, so an empty/zeroed snapshot.
    assert data["queue_waiting_count"] == 0
    assert data["queue_running_job_ids"] == {"ai": [], "render": []}
    assert isinstance(data["queue_counts_by_status"], dict)

    # Provider latency: no checkpoints persisted yet.
    assert data["provider_latency"] == []


def test_system_metrics_reports_queue_throughput_and_provider_latency(
    settings: Settings, tmp_path: Path
) -> None:
    """Queue counts and provider latency reflect real persisted rows.

    Seeds one ``created`` job (a status the live scheduler never
    auto-selects -- only ``waiting`` jobs are, mirroring
    ``test_queue_status_reports_counts_by_status``'s own reasoning, so
    this can't race the background scheduler) plus two completed
    ``speech_recognition`` checkpoints, and confirms the endpoint derives
    its figures from those exact rows.
    """
    async def request_metrics() -> dict[str, Any]:
        app = create_app(settings)
        transport = ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(transport=transport, base_url="http://testserver") as client,
        ):
            # Seeded only once the app lifespan has initialized the
            # database (mirrors test_queue_api.py's scenario pattern) --
            # session_scope() has no session factory until then.
            video_id = _seed_video(tmp_path)
            with session_scope() as session:
                job = SqliteJobRepository(session).save(
                    Job(
                        video_id=video_id,
                        status=JobStatus.CREATED.value,
                        stage=Stage.VALIDATE.value,
                        priority=10,
                    )
                )
                repo = SqliteJobRepository(session)
                repo.save_checkpoint(
                    StageCheckpoint(
                        job_id=job.id,
                        stage=Stage.SPEECH_RECOGNITION.value,
                        completed=True,
                        duration_ms=1_000,
                    )
                )
                repo.save_checkpoint(
                    StageCheckpoint(
                        job_id=job.id,
                        stage=Stage.SPEECH_RECOGNITION.value,
                        completed=True,
                        duration_ms=2_000,
                    )
                )
            response = await client.get("/api/v1/system/metrics")
        return response.json()["data"]

    data = asyncio.run(request_metrics())

    assert data["queue_waiting_count"] == 0
    assert data["queue_counts_by_status"][JobStatus.CREATED.value] == 1

    speech_entries = [
        entry
        for entry in data["provider_latency"]
        if entry["stage"] == Stage.SPEECH_RECOGNITION.value
    ]
    assert len(speech_entries) == 1
    entry = speech_entries[0]
    assert entry["provider_id"] == "faster-whisper"
    assert entry["sample_count"] == 2
    assert entry["average_duration_ms"] == 1_500.0
