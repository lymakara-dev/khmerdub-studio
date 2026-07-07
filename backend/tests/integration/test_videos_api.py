"""Video endpoint integration tests (part 20, Videos; ADR-0009/ADR-0010)."""

import asyncio
import base64
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.job import Job
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.video import Asset, Video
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


async def _create_project(client: AsyncClient, name: str = "Demo") -> str:
    """Create a project over HTTP and return its id."""
    response = await client.post(
        "/api/v1/projects", json={"name": name, "root_path": "/projects/demo"}
    )
    return str(response.json()["data"]["id"])


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video directly, returning the video's id.

    Bypasses ``/videos/import`` (which auto-creates a job per ADR-0010),
    so scenarios that need a video with *no* linked job seed it this way
    instead.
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


def _seed_job(video_id: UUID) -> Job:
    """Persist a job directly, linking it to ``video_id``."""
    with session_scope() as session:
        return SqliteJobRepository(session).save(
            Job(video_id=video_id, status="created", stage=Stage.VALIDATE.value)
        )


def _seed_asset(
    video_id: UUID, asset_type: str, file_path: Path, content: bytes
) -> UUID:
    """Write ``content`` to ``file_path`` and seed a matching asset row."""
    file_path.write_bytes(content)
    with session_scope() as session:
        asset = SqliteVideoRepository(session).save_asset(
            Asset(video_id=video_id, asset_type=asset_type, file_path=str(file_path))
        )
        return asset.id


def test_import_videos_reports_per_path_outcomes(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A batch import reports imported/skipped per path (ADR-0009)."""
    valid_path = make_sample_video(tmp_path / "clip.mp4", duration=0.5)
    missing_path = tmp_path / "missing.mp4"
    duplicate_source = make_sample_video(tmp_path / "dup_source.mp4", duration=0.7)
    duplicate_copy = tmp_path / "dup_copy.mp4"
    duplicate_copy.write_bytes(duplicate_source.read_bytes())

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            response = await client.post(
                "/api/v1/videos/import",
                json={
                    "project_id": project_id,
                    "paths": [
                        str(valid_path),
                        str(missing_path),
                        str(duplicate_source),
                        str(duplicate_copy),
                    ],
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    imported_paths = {video["filename"] for video in data["imported"]}
    assert imported_paths == {"clip.mp4", "dup_source.mp4"}
    for video in data["imported"]:
        assert video["width"] == 64
        assert video["height"] == 48
        assert video["checksum"]

    skipped_by_path = {skip["path"]: skip for skip in data["skipped"]}
    assert skipped_by_path[str(missing_path)]["code"] == "INVALID_MEDIA"
    assert skipped_by_path[str(duplicate_copy)]["code"] == "DUPLICATE_VIDEO"


def test_import_videos_detects_duplicate_against_stored_video(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A second import of identical content is skipped as a duplicate."""
    source = make_sample_video(tmp_path / "source.mp4")
    copy_path = tmp_path / "copy.mp4"
    copy_path.write_bytes(source.read_bytes())

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            second = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(copy_path)]},
            )
        return second.json()

    payload = asyncio.run(scenario())

    assert payload["data"]["imported"] == []
    assert len(payload["data"]["skipped"]) == 1
    assert payload["data"]["skipped"][0]["code"] == "DUPLICATE_VIDEO"


def test_import_videos_unknown_project_returns_not_found(settings: Settings) -> None:
    """Importing into an unknown project fails the whole request with 404."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post(
                "/api/v1/videos/import",
                json={"project_id": str(uuid4()), "paths": ["/tmp/whatever.mp4"]},
            )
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


def test_import_videos_rejects_extra_fields(settings: Settings) -> None:
    """The import payload rejects unknown fields (extra=forbid)."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            response = await client.post(
                "/api/v1/videos/import",
                json={
                    "project_id": project_id,
                    "paths": ["/tmp/whatever.mp4"],
                    "extra": "nope",
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


def test_import_videos_rejects_empty_paths(settings: Settings) -> None:
    """The import payload requires at least one path."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            response = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": []},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


def test_get_video_returns_stored_video(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A newly imported video is retrievable by its identifier."""
    source = make_sample_video(tmp_path / "clip.mp4")

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            imported = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            video_id = imported.json()["data"]["imported"][0]["id"]
            response = await client.get(f"/api/v1/videos/{video_id}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert payload["data"]["filename"] == "clip.mp4"


def test_get_missing_video_returns_not_found(settings: Settings) -> None:
    """Requesting an unknown video returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/videos/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "VIDEO_NOT_FOUND",
            "message": "The requested video does not exist.",
            "recoverable": True,
        },
    }


def test_delete_video_removes_it(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Deleting a video removes it; a later GET returns 404."""
    source = make_sample_video(tmp_path / "clip.mp4")

    async def scenario() -> tuple[int, dict[str, Any], int]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            imported = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            video_id = imported.json()["data"]["imported"][0]["id"]
            deleted = await client.delete(f"/api/v1/videos/{video_id}")
            lookup = await client.get(f"/api/v1/videos/{video_id}")
        return deleted.status_code, deleted.json(), lookup.status_code

    delete_status, payload, lookup_status = asyncio.run(scenario())

    assert delete_status == 200
    assert payload == {"success": True, "data": None, "meta": {}}
    assert lookup_status == 404


def test_delete_missing_video_returns_not_found(settings: Settings) -> None:
    """Deleting an unknown video returns the 404 error envelope."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.delete(f"/api/v1/videos/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "VIDEO_NOT_FOUND"


def test_list_videos_returns_projects_videos_in_order(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Listing a project's videos returns them ordered by creation time."""
    first_path = make_sample_video(tmp_path / "first.mp4", duration=0.5)
    second_path = make_sample_video(tmp_path / "second.mp4", duration=0.7)

    async def scenario() -> tuple[str, list[str]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            other_project_id = await _create_project(client, name="Other")
            await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(first_path)]},
            )
            await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(second_path)]},
            )
            # Seed the other project so listing proves it filters correctly.
            await client.post(
                "/api/v1/videos/import",
                json={"project_id": other_project_id, "paths": [str(first_path)]},
            )
            response = await client.get(
                "/api/v1/videos", params={"project_id": project_id}
            )
        return project_id, [video["filename"] for video in response.json()["data"]]

    project_id, filenames = asyncio.run(scenario())

    assert filenames == ["first.mp4", "second.mp4"]


def test_list_videos_unknown_project_returns_not_found(settings: Settings) -> None:
    """Listing videos for an unknown project returns 404."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(
                "/api/v1/videos", params={"project_id": str(uuid4())}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "PROJECT_NOT_FOUND"


def test_list_videos_requires_project_id_query_param(settings: Settings) -> None:
    """Omitting ``project_id`` fails request validation."""

    async def scenario() -> int:
        async with _client(settings) as client:
            response = await client.get("/api/v1/videos")
        return response.status_code

    status_code = asyncio.run(scenario())

    assert status_code == 422


# -- GET /videos/{id}/assets (ADR-0010) ---------------------------------


def test_get_video_assets_returns_all_asset_types(
    settings: Settings, tmp_path: Path
) -> None:
    """Every seeded asset type round-trips as base64 of its raw bytes."""
    thumbnail_bytes = b"\xff\xd8\xff\xe0fake-jpeg-bytes"
    waveform_bytes = b'{"sampleRate": 16000, "durationMs": 500, "peaks": [[0, 1]]}'
    audio_bytes = b"RIFF....WAVEfake-audio-bytes"

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            _seed_asset(
                video_id, "thumbnail", tmp_path / "thumbnail.jpg", thumbnail_bytes
            )
            _seed_asset(
                video_id, "waveform", tmp_path / "waveform.json", waveform_bytes
            )
            _seed_asset(video_id, "audio", tmp_path / "audio.wav", audio_bytes)
            response = await client.get(f"/api/v1/videos/{video_id}/assets")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    by_type = {asset["asset_type"]: asset for asset in payload["data"]}
    assert set(by_type) == {"thumbnail", "waveform", "audio"}
    assert base64.b64decode(by_type["thumbnail"]["content_base64"]) == thumbnail_bytes
    assert base64.b64decode(by_type["waveform"]["content_base64"]) == waveform_bytes
    assert base64.b64decode(by_type["audio"]["content_base64"]) == audio_bytes
    for asset in payload["data"]:
        assert UUID(asset["id"])


def test_get_video_assets_returns_empty_list_when_none_generated(
    settings: Settings, tmp_path: Path
) -> None:
    """A video with zero assets returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            response = await client.get(f"/api/v1/videos/{video_id}/assets")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_video_assets_unknown_video_returns_not_found(settings: Settings) -> None:
    """An unknown video id returns 404 ``VIDEO_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/videos/{uuid4()}/assets")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "VIDEO_NOT_FOUND"


# -- VideoData.job_id (ADR-0010) -----------------------------------------


def test_import_response_includes_linked_job_id(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A freshly imported video's ``job_id`` matches its auto-created job."""
    source = make_sample_video(tmp_path / "clip.mp4")

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            imported = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            video = imported.json()["data"]["imported"][0]
            job_response = await client.get(f"/api/v1/jobs/{video['job_id']}")
        return video, job_response.json()

    video, job_payload = asyncio.run(scenario())

    assert video["job_id"] is not None
    assert job_payload["success"] is True
    assert job_payload["data"]["video_id"] == video["id"]


def test_get_and_list_video_include_linked_job_id(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """``GET /videos/{id}`` and ``GET /videos`` both surface ``job_id``."""
    source = make_sample_video(tmp_path / "clip.mp4")

    async def scenario() -> tuple[dict[str, Any], dict[str, Any]]:
        async with _client(settings) as client:
            project_id = await _create_project(client)
            imported = await client.post(
                "/api/v1/videos/import",
                json={"project_id": project_id, "paths": [str(source)]},
            )
            video_id = imported.json()["data"]["imported"][0]["id"]
            get_response = await client.get(f"/api/v1/videos/{video_id}")
            list_response = await client.get(
                "/api/v1/videos", params={"project_id": project_id}
            )
        return get_response.json(), list_response.json()

    get_payload, list_payload = asyncio.run(scenario())

    assert get_payload["data"]["job_id"] is not None
    assert list_payload["data"][0]["job_id"] == get_payload["data"]["job_id"]


def test_video_data_job_id_null_when_no_linked_job(
    settings: Settings, tmp_path: Path
) -> None:
    """A video seeded without a job reports ``job_id: null``."""

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            response = await client.get(f"/api/v1/videos/{video_id}")
        return response.json()

    payload = asyncio.run(scenario())

    assert payload["data"]["job_id"] is None


def test_video_data_job_id_uses_most_recent_job_when_multiple_exist(
    settings: Settings, tmp_path: Path
) -> None:
    """If a video somehow has more than one job, the most recent id wins."""

    async def scenario() -> tuple[dict[str, Any], UUID]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            _seed_job(video_id)
            latest_job = _seed_job(video_id)
            response = await client.get(f"/api/v1/videos/{video_id}")
        return response.json(), latest_job.id

    payload, latest_job_id = asyncio.run(scenario())

    assert payload["data"]["job_id"] == str(latest_job_id)
