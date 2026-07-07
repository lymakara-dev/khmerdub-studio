"""SSE event stream integration test (ADR-0008; part 20, Streaming).

Confirms the single ``GET /api/v1/events`` endpoint actually delivers
events published on the live queue engine's event bus to a real streaming
HTTP client, not just that the bus/scheduler work in isolation (already
covered by WP-1's scheduler tests).

This test runs a real ``uvicorn`` server on a loopback socket instead of
httpx's in-process ``ASGITransport`` (used everywhere else in this test
suite). ``ASGITransport.handle_async_request`` buffers an entire ASGI app
call into a list of body parts and only returns an ``httpx.Response`` once
that call *completes* — fine for ordinary request/response endpoints, but
the SSE endpoint's ASGI call never completes while a client is connected,
so ``ASGITransport`` would hang forever waiting for it. A real server socket
delivers each chunk to the client as it is sent, which is what an actual
Electron SSE consumer observes.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

import uvicorn
from httpx import AsyncClient

from backend.app.application.commands import queue as queue_commands
from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.main import create_app


@asynccontextmanager
async def _running_server(settings: Settings) -> AsyncIterator[str]:
    """Serve the real application on a loopback socket; yield its base URL."""
    app = create_app(settings)
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())
    try:
        await asyncio.wait_for(_wait_until_started(server), timeout=10.0)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await server_task


async def _wait_until_started(server: uvicorn.Server) -> None:
    """Poll uvicorn's own readiness flag; no request can land before this."""
    while not server.started:
        await asyncio.sleep(0.01)


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id.

    ``source_path`` points at a real, readable file under ``tmp_path``
    (Phase 8, ADR-0010): the real ``ValidateWorker`` now confirms the
    source file actually exists before the job can progress far enough to
    reach ``job.completed``. ``audio_codec`` is left ``None`` (the
    ``Video`` default) so the real ``ExtractAudioWorker`` skips ffmpeg
    work entirely for this event-plumbing test.
    """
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


def _create_job(video_id: UUID) -> Job:
    """Create a job in the ``created`` status (dev/test-only use case)."""
    return queue_commands.create_job(video_id)


def test_sse_stream_delivers_engine_events_for_a_running_job(
    settings: Settings, tmp_path: Path
) -> None:
    """GET /api/v1/events streams named SSE frames for real engine events."""

    async def scenario() -> tuple[str, list[str], dict[str, Any] | None]:
        async with (
            _running_server(settings) as base_url,
            AsyncClient(base_url=base_url) as client,
        ):
            event_names: list[str] = []
            completed_payload: dict[str, Any] | None = None

            async def read_stream() -> None:
                nonlocal completed_payload
                async with client.stream("GET", "/api/v1/events") as response:
                    current_event: str | None = None
                    async for line in response.aiter_lines():
                        if line.startswith("event: "):
                            current_event = line.removeprefix("event: ")
                            event_names.append(current_event)
                        elif (
                            line.startswith("data: ") and current_event is not None
                        ):
                            if current_event == "job.completed":
                                completed_payload = json.loads(
                                    line.removeprefix("data: ")
                                )
                                return

            reader = asyncio.create_task(read_stream())
            # Give the SSE endpoint a chance to subscribe before anything
            # is published; the job.completed terminal event only fires
            # after nine real thread-pool checkpoint round trips, which
            # leaves ample margin even if this hand-off is slower on a
            # loaded CI box.
            await asyncio.sleep(0.1)

            video_id = _seed_video(tmp_path)
            job = _create_job(video_id)
            start_response = await client.post(
                "/api/v1/queue/start", json={"job_id": str(job.id)}
            )
            assert start_response.status_code == 200

            await asyncio.wait_for(reader, timeout=5.0)
            return str(job.id), event_names, completed_payload

    job_id, event_names, completed_payload = asyncio.run(scenario())

    assert "queue.updated" in event_names
    assert "job.started" in event_names
    assert "stage.started" in event_names
    assert "stage.completed" in event_names
    assert "job.completed" in event_names
    assert completed_payload is not None
    assert completed_payload["jobId"] == job_id
