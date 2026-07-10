"""Render-jobs endpoint integration tests (part 20 extension; ADR-0016).

Covers ``GET /api/v1/jobs/{id}/render-jobs``: the metadata-only read API
for a job's render records. Jobs are seeded directly through the
repository at ``completed`` status (a status the background scheduler
never auto-selects, so it cannot race these assertions), and render rows
are seeded through ``save_render_job`` — the same repository call the
``RenderingWorker`` itself uses.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.job import Job, RenderJob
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


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[AsyncClient]:
    """Serve the application over an in-process transport."""
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video directly, returning the video's id."""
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


def _seed_job(video_id: UUID) -> Job:
    """Persist a completed job directly, bypassing the scheduler."""
    with session_scope() as session:
        return SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.COMPLETED.value,
                stage=Stage.RENDERING.value,
                priority=10,
            )
        )


def _seed_render_job(
    job_id: UUID,
    *,
    encoder: str = "h264_nvenc",
    preset: str = "standard",
    output_path: str = "media/video-1/rendering/job-1.mp4",
    completed: bool = True,
    render_duration_ms: int | None = 4_200,
) -> RenderJob:
    """Persist one render record for ``job_id`` directly."""
    with session_scope() as session:
        return SqliteJobRepository(session).save_render_job(
            RenderJob(
                job_id=job_id,
                encoder=encoder,
                preset=preset,
                output_path=output_path,
                completed=completed,
                render_duration_ms=render_duration_ms,
            )
        )


# -- GET /jobs/{id}/render-jobs (ADR-0016) ---------------------------------


def test_get_job_render_jobs_returns_them_with_fields_intact(
    settings: Settings, tmp_path: Path
) -> None:
    """Seeded render records come back with their metadata fields intact."""

    async def scenario() -> tuple[int, dict[str, Any], str]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id)
            _seed_render_job(
                job.id,
                encoder="h264_nvenc",
                preset="standard",
                output_path=f"media/{video_id}/rendering/{job.id}.mp4",
                render_duration_ms=4_200,
            )
            _seed_render_job(
                job.id,
                encoder="libx264",
                preset="draft",
                output_path=f"media/{video_id}/rendering/{job.id}.mp4",
                render_duration_ms=None,
            )
            response = await client.get(f"/api/v1/jobs/{job.id}/render-jobs")
        return response.status_code, response.json(), str(job.id)

    status_code, payload, job_id = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert len(data) == 2
    by_encoder = {item["encoder"]: item for item in data}
    assert set(by_encoder) == {"h264_nvenc", "libx264"}
    nvenc = by_encoder["h264_nvenc"]
    assert nvenc["preset"] == "standard"
    assert nvenc["output_path"].endswith(".mp4")
    assert nvenc["completed"] is True
    assert nvenc["render_duration_ms"] == 4_200
    fallback = by_encoder["libx264"]
    assert fallback["preset"] == "draft"
    assert fallback["render_duration_ms"] is None
    for item in data:
        assert item["job_id"] == job_id


def test_get_job_render_jobs_serializes_the_documented_shape(
    settings: Settings, tmp_path: Path
) -> None:
    """Each record serializes exactly the ADR-0016 metadata fields.

    UUIDs serialize as their canonical strings, timestamps as ISO strings,
    and no base64/content field ever appears — the read API is metadata
    only (ADR-0016 deliberately does not reuse ADR-0010's convention).
    """

    async def scenario() -> tuple[int, dict[str, Any], str]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id)
            render_job = _seed_render_job(job.id)
            response = await client.get(f"/api/v1/jobs/{job.id}/render-jobs")
        return response.status_code, response.json(), str(render_job.id)

    status_code, payload, render_job_id = asyncio.run(scenario())

    assert status_code == 200
    data = payload["data"]
    assert len(data) == 1
    item = data[0]
    assert set(item) == {
        "id",
        "job_id",
        "encoder",
        "preset",
        "output_path",
        "completed",
        "render_duration_ms",
        "created_at",
        "updated_at",
    }
    assert item["id"] == render_job_id
    assert UUID(item["id"])
    assert UUID(item["job_id"])
    assert isinstance(item["created_at"], str)
    assert isinstance(item["updated_at"], str)
    assert "content_base64" not in item


def test_get_job_render_jobs_returns_empty_list_when_stage_not_run(
    settings: Settings, tmp_path: Path
) -> None:
    """A job with zero render records returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id)
            response = await client.get(f"/api/v1/jobs/{job.id}/render-jobs")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_job_render_jobs_unknown_job_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown job id returns 404 ``JOB_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/jobs/{uuid4()}/render-jobs")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "JOB_NOT_FOUND",
            "message": "The requested job does not exist.",
            "recoverable": True,
        },
    }
