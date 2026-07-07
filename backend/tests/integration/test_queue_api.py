"""Queue and job endpoint integration tests (part 20, Queue / Jobs).

Serves the real application (queue engine initialized, scheduler running via
the lifespan — WP-2 wires ``Scheduler.start()``/``stop()`` into it) so these
tests exercise the actual HTTP -> application -> scheduler path, not a
stand-in. Fixtures seed jobs directly through the repository at whichever
status a scenario needs; jobs seeded in a status the scheduler never
auto-selects (anything but ``waiting``) are safe from that background
scheduler racing the test's own assertions.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from backend.app.application.commands import queue as queue_commands
from backend.app.application.events import Event
from backend.app.application.queue.engine import get_event_bus
from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import STAGE_ORDER, Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.main import create_app


@asynccontextmanager
async def _client(settings: Settings) -> AsyncIterator[AsyncClient]:
    """Serve the application, with the queue engine and scheduler live."""
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id.

    ``source_path`` points at a real, readable file under ``tmp_path``
    (Phase 8, ADR-0010): the real ``ValidateWorker`` now sits in
    ``default_stage_registry()`` and confirms the source file actually
    exists, so a placeholder path like the pre-Phase-8 fixture would fail
    every test whose job actually runs through the live scheduler.
    ``audio_codec`` is left ``None`` (the ``Video`` default) so the real
    ``ExtractAudioWorker`` skips ffmpeg work entirely for these tests.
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


def _seed_job(
    video_id: UUID,
    *,
    status_value: str,
    error_code: str | None = None,
    error_message: str | None = None,
) -> Job:
    """Persist a job directly at a given status, bypassing the scheduler."""
    with session_scope() as session:
        return SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=status_value,
                stage=Stage.VALIDATE.value,
                priority=10,
                error_code=error_code,
                error_message=error_message,
            )
        )


def _create_job(video_id: UUID) -> Job:
    """Create a job in the ``created`` status (dev/test-only use case)."""
    return queue_commands.create_job(video_id)


async def _wait_for_event(name: str, *, job_id: UUID, timeout: float = 5.0) -> None:
    """Block until the named event fires for the given job.

    A race-free terminal signal (per WP-1's lead note on flaky polling):
    waits on the event bus itself rather than polling job status.
    """
    matched = asyncio.Event()

    def handler(event: Event) -> None:
        if event.name == name and event.payload.get("jobId") == str(job_id):
            matched.set()

    unsubscribe = get_event_bus().subscribe(handler)
    try:
        await asyncio.wait_for(matched.wait(), timeout=timeout)
    finally:
        unsubscribe()


# -- POST /queue/start -------------------------------------------------


def test_start_job_moves_created_to_waiting(
    settings: Settings, tmp_path: Path
) -> None:
    """POST /queue/start advances a created job into waiting."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _create_job(video_id)
            response = await client.post(
                "/api/v1/queue/start", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert payload["data"]["status"] == JobStatus.WAITING.value
    assert payload["data"]["stage"] == Stage.VALIDATE.value


def test_start_already_cancelled_job_returns_queue_busy(
    settings: Settings, tmp_path: Path
) -> None:
    """POST /queue/start on a terminal job is an illegal transition."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id, status_value=JobStatus.CANCELLED.value)
            response = await client.post(
                "/api/v1/queue/start", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 409
    assert payload["error"]["code"] == "QUEUE_BUSY"
    assert payload["error"]["recoverable"] is True


def test_queue_action_rejects_missing_job_id(settings: Settings) -> None:
    """An empty payload fails validation with the standard envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post("/api/v1/queue/start", json={})
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


# -- error paths shared by every queue action ---------------------------


def test_all_queue_actions_return_job_not_found_for_unknown_job(
    settings: Settings,
) -> None:
    """Every queue action reports JOB_NOT_FOUND for an unknown job id."""

    async def scenario() -> list[tuple[int, dict[str, Any]]]:
        async with _client(settings) as client:
            unknown = str(uuid4())
            results = []
            for action in ("start", "pause", "resume", "cancel", "retry"):
                response = await client.post(
                    f"/api/v1/queue/{action}", json={"job_id": unknown}
                )
                results.append((response.status_code, response.json()))
        return results

    results = asyncio.run(scenario())

    for status_code, payload in results:
        assert status_code == 404
        assert payload["error"]["code"] == "JOB_NOT_FOUND"


def test_pause_resume_retry_on_created_job_return_queue_busy(
    settings: Settings, tmp_path: Path
) -> None:
    """Pause/resume/retry are illegal on a job that never left ``created``."""

    async def scenario() -> list[tuple[int, dict[str, Any]]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            results = []
            for action in ("pause", "resume", "retry"):
                job = _seed_job(video_id, status_value=JobStatus.CREATED.value)
                response = await client.post(
                    f"/api/v1/queue/{action}", json={"job_id": str(job.id)}
                )
                results.append((response.status_code, response.json()))
        return results

    results = asyncio.run(scenario())

    for status_code, payload in results:
        assert status_code == 409
        assert payload["error"]["code"] == "QUEUE_BUSY"


# -- POST /queue/cancel --------------------------------------------------


def test_cancel_created_job_succeeds(settings: Settings, tmp_path: Path) -> None:
    """POST /queue/cancel cancels a job that never started running."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _create_job(video_id)
            response = await client.post(
                "/api/v1/queue/cancel", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": None, "meta": {}}


def test_cancel_already_cancelled_job_returns_queue_busy(
    settings: Settings, tmp_path: Path
) -> None:
    """A second cancel of the same job is an illegal transition."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id, status_value=JobStatus.CANCELLED.value)
            response = await client.post(
                "/api/v1/queue/cancel", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 409
    assert payload["error"]["code"] == "QUEUE_BUSY"


# -- POST /queue/resume, /queue/retry ------------------------------------


def test_resume_paused_job_returns_to_waiting(
    settings: Settings, tmp_path: Path
) -> None:
    """POST /queue/resume moves a paused job back to waiting."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id, status_value=JobStatus.PAUSED.value)
            response = await client.post(
                "/api/v1/queue/resume", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["data"]["status"] == JobStatus.WAITING.value


def test_retry_failed_job_returns_to_waiting(
    settings: Settings, tmp_path: Path
) -> None:
    """POST /queue/retry requeues a failed job regardless of error classification."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(
                video_id,
                status_value=JobStatus.FAILED.value,
                error_code="INVALID_MEDIA",
            )
            response = await client.post(
                "/api/v1/queue/retry", json={"job_id": str(job.id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["data"]["status"] == JobStatus.WAITING.value


# -- GET /queue/status ----------------------------------------------------


def test_queue_status_reports_counts_by_status(
    settings: Settings, tmp_path: Path
) -> None:
    """GET /queue/status summarizes job counts without disturbing the queue.

    Every seeded status here is one the scheduler never auto-selects
    (only ``waiting`` jobs are), so this snapshot cannot race the live
    background scheduler running under this app's lifespan.
    """

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            _seed_job(video_id, status_value=JobStatus.CREATED.value)
            _seed_job(video_id, status_value=JobStatus.PAUSED.value)
            _seed_job(video_id, status_value=JobStatus.FAILED.value, error_code="X")
            _seed_job(video_id, status_value=JobStatus.CANCELLED.value)
            _seed_job(video_id, status_value=JobStatus.COMPLETED.value)
            response = await client.get("/api/v1/queue/status")
        return response.json()["data"]

    data = asyncio.run(scenario())

    counts = data["counts_by_status"]
    assert counts[JobStatus.CREATED.value] == 1
    assert counts[JobStatus.PAUSED.value] == 1
    assert counts[JobStatus.FAILED.value] == 1
    assert counts[JobStatus.CANCELLED.value] == 1
    assert counts[JobStatus.COMPLETED.value] == 1
    assert counts[JobStatus.WAITING.value] == 0
    assert data["waiting_count"] == 0
    assert data["running_job_ids"] == {"ai": [], "render": []}


# -- GET /jobs, /jobs/{id} ------------------------------------------------


def test_list_jobs_returns_every_job_and_supports_status_filter(
    settings: Settings, tmp_path: Path
) -> None:
    """GET /jobs lists every job; ?status= filters to the ADR-0008 vocabulary."""

    async def scenario() -> tuple[str, str, list[dict[str, Any]], list[dict[str, Any]]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            created = _seed_job(video_id, status_value=JobStatus.CREATED.value)
            failed = _seed_job(
                video_id, status_value=JobStatus.FAILED.value, error_code="TIMEOUT"
            )
            all_response = await client.get("/api/v1/jobs")
            filtered_response = await client.get(
                "/api/v1/jobs", params={"status": "failed"}
            )
        return (
            str(created.id),
            str(failed.id),
            all_response.json()["data"],
            filtered_response.json()["data"],
        )

    created_id, failed_id, all_jobs, failed_jobs = asyncio.run(scenario())

    all_ids = {entry["id"] for entry in all_jobs}
    assert {created_id, failed_id}.issubset(all_ids)
    assert [entry["id"] for entry in failed_jobs] == [failed_id]
    assert failed_jobs[0]["error_code"] == "TIMEOUT"


def test_get_job_returns_stored_job(settings: Settings, tmp_path: Path) -> None:
    """A seeded job is retrievable by its identifier."""

    async def scenario() -> tuple[str, int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(video_id, status_value=JobStatus.CREATED.value)
            response = await client.get(f"/api/v1/jobs/{job.id}")
        return str(job.id), response.status_code, response.json()

    job_id, status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["data"]["id"] == job_id
    assert payload["data"]["status"] == JobStatus.CREATED.value


def test_get_missing_job_returns_not_found(settings: Settings) -> None:
    """Requesting an unknown job returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/jobs/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "JOB_NOT_FOUND"


# -- GET /jobs/{id}/stages, /jobs/{id}/logs -------------------------------


def test_get_job_stages_returns_every_completed_checkpoint(
    settings: Settings, tmp_path: Path
) -> None:
    """A completed job's stage checkpoints cover the full pipeline order."""

    async def scenario() -> list[dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _create_job(video_id)
            await client.post("/api/v1/queue/start", json={"job_id": str(job.id)})
            await _wait_for_event("job.completed", job_id=job.id)
            response = await client.get(f"/api/v1/jobs/{job.id}/stages")
        return response.json()["data"]

    stages = asyncio.run(scenario())

    assert {stage["stage"] for stage in stages} == {s.value for s in STAGE_ORDER}
    assert all(stage["completed"] for stage in stages)


def test_get_job_stages_missing_job_returns_not_found(settings: Settings) -> None:
    """Requesting stages for an unknown job returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/jobs/{uuid4()}/stages")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "JOB_NOT_FOUND"


def test_get_job_logs_lists_stage_history_for_completed_job(
    settings: Settings, tmp_path: Path
) -> None:
    """A completed job's logs cover one entry per completed stage."""

    async def scenario() -> list[dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _create_job(video_id)
            await client.post("/api/v1/queue/start", json={"job_id": str(job.id)})
            await _wait_for_event("job.completed", job_id=job.id)
            response = await client.get(f"/api/v1/jobs/{job.id}/logs")
        return response.json()["data"]

    logs = asyncio.run(scenario())

    assert len(logs) == len(STAGE_ORDER)
    assert all(entry["level"] == "info" for entry in logs)


def test_get_job_logs_includes_terminal_error_for_failed_job(
    settings: Settings, tmp_path: Path
) -> None:
    """A failed job's logs include its terminal error message."""

    async def scenario() -> list[dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            job = _seed_job(
                video_id,
                status_value=JobStatus.FAILED.value,
                error_code="INVALID_MEDIA",
                error_message="Corrupt container",
            )
            response = await client.get(f"/api/v1/jobs/{job.id}/logs")
        return response.json()["data"]

    logs = asyncio.run(scenario())

    assert len(logs) == 1
    assert logs[0]["level"] == "error"
    assert logs[0]["message"] == "Corrupt container"


def test_get_job_logs_missing_job_returns_not_found(settings: Settings) -> None:
    """Requesting logs for an unknown job returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/jobs/{uuid4()}/logs")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "JOB_NOT_FOUND"
