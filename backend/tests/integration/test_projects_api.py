"""Project endpoint integration tests."""

import asyncio
import base64
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from backend.app.config import Settings
from backend.app.domain.entities import (
    Asset,
    Job,
    Project,
    RenderJob,
    Speaker,
    StageCheckpoint,
    Transcript,
    TranscriptSegment,
    Translation,
    TtsOutput,
    Video,
    VoiceAssignment,
)
from backend.app.infrastructure.database import models
from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.integrity import find_orphan_rows
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteSettingsRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    create_database_engine,
    session_scope,
)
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


def _create_payload(name: str = "Demo") -> dict[str, Any]:
    """Return a valid project creation payload."""
    return {"name": name, "root_path": "/projects/demo"}


def _parse_timestamp(value: str) -> datetime:
    """Parse an API timestamp into a naive UTC datetime for comparison."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _naive_utc_now() -> datetime:
    """Return the current UTC time without timezone info."""
    return datetime.now(UTC).replace(tzinfo=None)


def _seed_project_tree() -> UUID:
    """Persist a project owning one row in every dependent table."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Tree", root_path="/projects/tree")
        )
        videos = SqliteVideoRepository(session)
        video = videos.save(
            Video(
                project_id=project.id,
                filename="episode.mp4",
                source_path="/projects/tree/episode.mp4",
                width=1920,
                height=1080,
                fps=29.97,
                duration_ms=90_000,
                video_codec="h264",
                checksum="abc123",
                audio_codec="aac",
            )
        )
        videos.save_asset(
            Asset(video_id=video.id, asset_type="thumbnail", file_path="/t.png")
        )
        jobs = SqliteJobRepository(session)
        job = jobs.save(Job(video_id=video.id, status="queued", stage="transcribe"))
        jobs.save_checkpoint(StageCheckpoint(job_id=job.id, stage="transcribe"))
        jobs.save_render_job(
            RenderJob(job_id=job.id, encoder="nvenc", preset="fast", output_path="/o")
        )
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.save(
            Transcript(
                video_id=video.id,
                provider="faster-whisper",
                language="en",
                raw_json="{}",
            )
        )
        speaker = transcripts.save_speaker(
            Speaker(transcript_id=transcript.id, label="SPEAKER_00")
        )
        segments = transcripts.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=0,
                    start_ms=0,
                    end_ms=900,
                    text="segment",
                    speaker_id=speaker.id,
                )
            ]
        )
        translations = SqliteTranslationRepository(session)
        translation = translations.save(
            Translation(
                transcript_id=transcript.id,
                segment_id=segments[0].id,
                source_text="hello",
                translated_text="សួស្តី",
                provider="ollama",
            )
        )
        translations.save_tts_output(
            TtsOutput(
                translation_id=translation.id,
                audio_path="/tts.wav",
                duration_ms=800,
                checksum="tts01",
            )
        )
        translations.save_voice_assignment(
            VoiceAssignment(speaker_id=speaker.id, provider="xtts", voice_name="km-f")
        )
        SqliteSettingsRepository(session).set(
            "render.encoder", "nvenc", "string", project_id=project.id
        )
        return project.id


def _count_rows(model: type[Base]) -> int:
    """Return the number of rows stored for the supplied model."""
    with session_scope() as session:
        return int(
            session.execute(select(func.count()).select_from(model)).scalar_one()
        )


def test_create_project_returns_created_envelope(settings: Settings) -> None:
    """Creating a project returns 201 with the standard success envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post("/api/v1/projects", json=_create_payload())
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 201
    assert payload["success"] is True
    assert payload["meta"] == {}
    data = payload["data"]
    assert data["name"] == "Demo"
    assert data["root_path"] == "/projects/demo"
    assert data["description"] is None
    assert data["thumbnail_path"] is None
    assert data["last_opened_at"] is None
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_create_project_rejects_relative_root_path(settings: Settings) -> None:
    """A relative root path fails validation with the standard envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post(
                "/api/v1/projects",
                json={"name": "Demo", "root_path": "projects/demo"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["success"] is False
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["error"]["recoverable"] is True


def test_create_project_rejects_blank_name(settings: Settings) -> None:
    """A whitespace-only project name fails validation."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post(
                "/api/v1/projects",
                json={"name": "   ", "root_path": "/projects/demo"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


def test_get_project_returns_stored_project(settings: Settings) -> None:
    """A created project is retrievable by its identifier."""

    async def scenario() -> tuple[str, int, dict[str, Any]]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = str(created.json()["data"]["id"])
            response = await client.get(f"/api/v1/projects/{project_id}")
        return project_id, response.status_code, response.json()

    project_id, status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert payload["data"]["id"] == project_id
    assert payload["data"]["name"] == "Demo"


def test_get_missing_project_returns_not_found(settings: Settings) -> None:
    """Requesting an unknown project returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/projects/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "PROJECT_NOT_FOUND",
            "message": "The requested project does not exist.",
            "recoverable": True,
        },
    }


def test_patch_updates_name_and_description(settings: Settings) -> None:
    """PATCH updates provided fields and can clear the description."""

    async def scenario() -> tuple[dict[str, Any], dict[str, Any]]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = created.json()["data"]["id"]
            renamed = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"name": "Renamed", "description": "A description"},
            )
            cleared = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"description": None},
            )
        return renamed.json()["data"], cleared.json()["data"]

    renamed, cleared = asyncio.run(scenario())

    assert renamed["name"] == "Renamed"
    assert renamed["description"] == "A description"
    assert cleared["name"] == "Renamed"
    assert cleared["description"] is None


def test_patch_missing_project_returns_not_found(settings: Settings) -> None:
    """Updating an unknown project returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.patch(
                f"/api/v1/projects/{uuid4()}", json={"name": "Ghost"}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "PROJECT_NOT_FOUND"


def test_patch_mark_opened_sets_server_timestamp(settings: Settings) -> None:
    """The recency trigger stamps last_opened_at with the server clock."""

    async def scenario() -> tuple[datetime, dict[str, Any], datetime]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = created.json()["data"]["id"]
            lower_bound = _naive_utc_now()
            response = await client.patch(
                f"/api/v1/projects/{project_id}", json={"mark_opened": True}
            )
            upper_bound = _naive_utc_now()
        return lower_bound, response.json()["data"], upper_bound

    lower_bound, data, upper_bound = asyncio.run(scenario())

    assert data["last_opened_at"] is not None
    opened_at = _parse_timestamp(data["last_opened_at"])
    assert lower_bound <= opened_at <= upper_bound
    # The trigger only touches recency; the name is unchanged.
    assert data["name"] == "Demo"


def test_patch_rejects_client_supplied_timestamp(settings: Settings) -> None:
    """A client-supplied last_opened_at is rejected and never persisted."""

    async def scenario() -> tuple[int, dict[str, Any], dict[str, Any]]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = created.json()["data"]["id"]
            response = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"last_opened_at": "2000-01-01T00:00:00Z"},
            )
            stored = await client.get(f"/api/v1/projects/{project_id}")
        return response.status_code, response.json(), stored.json()["data"]

    status_code, payload, stored = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert stored["last_opened_at"] is None


def test_list_orders_by_recency_with_never_opened_last(
    settings: Settings,
) -> None:
    """The list orders by last_opened_at desc, then updated_at desc."""

    async def scenario() -> tuple[list[str], list[str]]:
        async with _client(settings) as client:
            created_ids: list[str] = []
            for name in ("First", "Second", "Third", "Fourth"):
                response = await client.post(
                    "/api/v1/projects", json=_create_payload(name)
                )
                created_ids.append(response.json()["data"]["id"])
            # Open Second, then First: First becomes the most recent.
            await client.patch(
                f"/api/v1/projects/{created_ids[1]}", json={"mark_opened": True}
            )
            await client.patch(
                f"/api/v1/projects/{created_ids[0]}", json={"mark_opened": True}
            )
            listed = await client.get("/api/v1/projects")
        listed_ids = [entry["id"] for entry in listed.json()["data"]]
        return created_ids, listed_ids

    created_ids, listed_ids = asyncio.run(scenario())

    first, second, third, fourth = created_ids
    # Opened projects first (most recent first); never-opened projects
    # follow ordered by most recent update.
    assert listed_ids == [first, second, fourth, third]


def test_delete_missing_project_returns_not_found(settings: Settings) -> None:
    """Deleting an unknown project returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.delete(f"/api/v1/projects/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "PROJECT_NOT_FOUND"


def test_delete_project_removes_subtree_without_orphans(
    settings: Settings,
) -> None:
    """DELETE removes the whole dependent subtree and leaves no orphans."""
    dependent_models: list[type[Base]] = [
        models.Project,
        models.Video,
        models.Asset,
        models.Job,
        models.StageCheckpoint,
        models.RenderJob,
        models.Transcript,
        models.TranscriptSegment,
        models.Speaker,
        models.Translation,
        models.TtsOutput,
        models.VoiceAssignment,
        models.Setting,
    ]

    async def scenario() -> tuple[int, int, dict[str, Any], list[int]]:
        async with _client(settings) as client:
            project_id = _seed_project_tree()
            response = await client.delete(f"/api/v1/projects/{project_id}")
            lookup = await client.get(f"/api/v1/projects/{project_id}")
            counts = [_count_rows(model) for model in dependent_models]
        return response.status_code, lookup.status_code, response.json(), counts

    delete_status, lookup_status, payload, counts = asyncio.run(scenario())

    assert delete_status == 200
    assert payload == {"success": True, "data": None, "meta": {}}
    assert lookup_status == 404
    assert counts == [0] * len(dependent_models)

    engine = create_database_engine(settings)
    try:
        result = find_orphan_rows(engine)
    finally:
        engine.dispose()
    assert result.is_clean


# -- GET /projects/{id}/thumbnail (ADR-0017) --------------------------------


_NULL_THUMBNAIL_ENVELOPE = {
    "success": True,
    "data": {"content_base64": None, "mime_type": None},
    "meta": {},
}


def test_get_project_thumbnail_round_trips_real_file(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """The endpoint's base64 decodes byte-for-byte to the real thumbnail file."""
    source = make_sample_video(tmp_path / "clip.mp4")

    async def scenario() -> tuple[int, dict[str, Any], str]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = str(created.json()["data"]["id"])
            imported = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            video_id = str(imported.json()["data"]["imported"][0]["id"])
            response = await client.get(f"/api/v1/projects/{project_id}/thumbnail")
        return response.status_code, response.json(), video_id

    status_code, payload, video_id = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert data["mime_type"] == "image/jpeg"
    thumbnail_file = tmp_path / "data" / "media" / video_id / "thumbnail.jpg"
    assert thumbnail_file.is_file()
    assert base64.b64decode(data["content_base64"]) == thumbnail_file.read_bytes()


def test_get_project_thumbnail_unknown_project_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown project id returns the 404 ``PROJECT_NOT_FOUND`` envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/projects/{uuid4()}/thumbnail")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "PROJECT_NOT_FOUND",
            "message": "The requested project does not exist.",
            "recoverable": True,
        },
    }


def test_get_project_thumbnail_null_when_project_has_none(
    settings: Settings,
) -> None:
    """A project with no thumbnail returns success with null content."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            created = await client.post("/api/v1/projects", json=_create_payload())
            project_id = str(created.json()["data"]["id"])
            response = await client.get(f"/api/v1/projects/{project_id}/thumbnail")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == _NULL_THUMBNAIL_ENVELOPE


def test_get_project_thumbnail_null_for_dangling_path(
    settings: Settings, tmp_path: Path
) -> None:
    """A stored path with no file behind it returns null content, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            with session_scope() as session:
                project = SqliteProjectRepository(session).save(
                    Project(
                        name="Dangling",
                        root_path="/projects/dangling",
                        thumbnail_path=str(tmp_path / "missing-thumbnail.jpg"),
                    )
                )
            response = await client.get(f"/api/v1/projects/{project.id}/thumbnail")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == _NULL_THUMBNAIL_ENVELOPE
