"""User-export endpoint integration tests (Phase 18 WP-2; ADR-0018).

Covers ``POST /api/v1/videos/{id}/export`` against REAL artifacts: the
rendered fixture is a genuine ffmpeg render of a tiny sample video with
a real sine-tone dub track (the ``test_ffmpeg_render.py`` recipe), and
the subtitle fixtures are real mode-named SRT/VTT files with real Khmer
text, built by the same ``infrastructure.subtitles`` builders the WP-1
``ExportWorker`` uses and registered as ``asset_type='subtitle'`` rows.
Produced files are verified with real ffprobe (media) and content
read-back (subtitles) — never trusted from the response alone.
"""

import array
import asyncio
import json
import math
import subprocess
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.job import Job, RenderJob
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.transcript import TranscriptSegment
from backend.app.domain.entities.video import Asset, Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.probe import probe_media
from backend.app.infrastructure.ffmpeg.render import render_video
from backend.app.infrastructure.subtitles import (
    SubtitleFormat,
    SubtitleMode,
    build_cues,
    build_srt,
    build_vtt,
)
from backend.app.main import create_app

_KHMER_LINES = ("សួស្តី ពិភពលោក", "អរគុណច្រើន")
_ALL_ARTIFACTS = ["mp4", "mov", "mkv", "wav", "mp3", "srt", "vtt"]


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


def _write_dub_wav(path: Path, duration_ms: int) -> Path:
    """Write a mono 48 kHz 16-bit PCM sine-tone dub track."""
    sample_rate = 48000
    sample_count = int(sample_rate * duration_ms / 1000)
    samples = array.array(
        "h",
        (
            int(8000 * math.sin(2 * math.pi * 220 * index / sample_rate))
            for index in range(sample_count)
        ),
    )
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    return path


def _render_real_mp4(
    tmp_path: Path, make_sample_video: Callable[..., Path]
) -> Path:
    """Render a real dubbed MP4 the way ``test_ffmpeg_render.py`` does."""
    source = make_sample_video(tmp_path / "source.mp4", duration=1.0)
    dub = _write_dub_wav(tmp_path / "dub.wav", duration_ms=1000)
    rendered = tmp_path / "rendered.mp4"
    render_video(source, dub, rendered, encoder="libx264", source_duration_ms=1000)
    return rendered


def _seed_video(tmp_path: Path) -> UUID:
    """Persist a project and one video directly, returning the video's id."""
    source_path = tmp_path / "episode.mp4"
    if not source_path.exists():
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
                width=64,
                height=48,
                fps=10,
                duration_ms=1000,
                video_codec="h264",
                checksum="abc123",
            )
        )
        return video.id


def _seed_render_job(
    video_id: UUID, output_path: Path, *, completed: bool = True
) -> None:
    """Persist a completed job with one render record, bypassing the scheduler."""
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        job = repository.save(
            Job(
                video_id=video_id,
                status=JobStatus.COMPLETED.value,
                stage=Stage.EXPORT.value,
                priority=10,
            )
        )
        repository.save_render_job(
            RenderJob(
                job_id=job.id,
                encoder="libx264",
                preset="standard",
                output_path=str(output_path),
                completed=completed,
                render_duration_ms=1_000,
            )
        )


def _seed_subtitle_assets(video_id: UUID, export_dir: Path) -> None:
    """Write the six real mode-named subtitle files and their Asset rows.

    Uses the same builders and file naming (``<mode>.<srt|vtt>``) as the
    WP-1 ``ExportWorker``, with real Khmer translations.
    """
    export_dir.mkdir(parents=True, exist_ok=True)
    transcript_id = uuid4()
    segments = [
        TranscriptSegment(
            transcript_id=transcript_id,
            sequence=index,
            start_ms=index * 500,
            end_ms=index * 500 + 400,
            text=f"original line {index}",
        )
        for index in range(len(_KHMER_LINES))
    ]
    translations = {
        segment.id: khmer_text
        for segment, khmer_text in zip(segments, _KHMER_LINES, strict=True)
    }
    builders = {SubtitleFormat.SRT: build_srt, SubtitleFormat.VTT: build_vtt}
    with session_scope() as session:
        repository = SqliteVideoRepository(session)
        for mode in SubtitleMode:
            cues, _untranslated = build_cues(segments, translations, mode)
            for subtitle_format, builder in builders.items():
                path = export_dir / f"{mode.value}.{subtitle_format.value}"
                path.write_text(builder(cues), encoding="utf-8", newline="\n")
                repository.save_asset(
                    Asset(
                        video_id=video_id,
                        asset_type="subtitle",
                        file_path=str(path),
                    )
                )


def _probe_audio_codec(path: Path) -> str:
    """Return the first audio stream's codec name via real ffprobe."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    streams = json.loads(result.stdout)["streams"]
    codecs = [
        stream["codec_name"]
        for stream in streams
        if stream["codec_type"] == "audio"
    ]
    assert codecs, "expected at least one audio stream"
    return str(codecs[0])


# -- POST /videos/{id}/export: success paths ---------------------------------


def test_export_all_seven_artifacts_produces_validated_files(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A full export lands all seven deliverables, each independently valid."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            rendered = _render_real_mp4(tmp_path, make_sample_video)
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, rendered)
            _seed_subtitle_assets(video_id, tmp_path / "media_export")
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": _ALL_ARTIFACTS,
                    "subtitle_mode": "khmer",
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    results = payload["data"]["artifacts"]
    assert [item["artifact"] for item in results] == _ALL_ARTIFACTS
    for item in results:
        assert item["success"] is True, item
        assert item["overwritten"] is False
        assert item["reason"] is None

    by_artifact = {item["artifact"]: item for item in results}
    assert by_artifact["mp4"]["filename"] == "episode.mp4"
    assert by_artifact["srt"]["filename"] == "episode.khmer.srt"
    assert by_artifact["vtt"]["filename"] == "episode.khmer.vtt"

    # Real ffprobe validation of every media deliverable.
    for container in ("mp4", "mov", "mkv"):
        probed = probe_media(destination / f"episode.{container}")
        assert probed.video_codec == "h264"
        assert probed.audio_codec == "aac"
    with wave.open(str(destination / "episode.wav"), "rb") as wav_file:
        assert wav_file.getframerate() == 48000
        assert wav_file.getnframes() > 0
    assert _probe_audio_codec(destination / "episode.mp3") == "mp3"

    # Content read-back of both subtitle deliverables (real Khmer text).
    srt_content = (destination / "episode.khmer.srt").read_text(encoding="utf-8")
    assert " --> " in srt_content
    for khmer_line in _KHMER_LINES:
        assert khmer_line in srt_content
    vtt_content = (destination / "episode.khmer.vtt").read_text(encoding="utf-8")
    assert vtt_content.startswith("WEBVTT")
    for khmer_line in _KHMER_LINES:
        assert khmer_line in vtt_content


def test_export_defaults_to_khmer_subtitle_mode(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Omitting ``subtitle_mode`` copies the khmer files (ADR-0018 default)."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            rendered = _render_real_mp4(tmp_path, make_sample_video)
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, rendered)
            _seed_subtitle_assets(video_id, tmp_path / "media_export")
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": ["srt"],
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    item = payload["data"]["artifacts"][0]
    assert item["success"] is True
    assert item["filename"] == "episode.khmer.srt"
    assert (destination / "episode.khmer.srt").is_file()


def test_export_second_run_reports_overwritten(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Overwrite is allowed and reported: the second export flags it."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[dict[str, Any], dict[str, Any]]:
        async with _client(settings) as client:
            rendered = _render_real_mp4(tmp_path, make_sample_video)
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, rendered)
            body = {
                "destination_path": str(destination),
                "artifacts": ["mp4"],
            }
            first = await client.post(
                f"/api/v1/videos/{video_id}/export", json=body
            )
            second = await client.post(
                f"/api/v1/videos/{video_id}/export", json=body
            )
        return first.json(), second.json()

    first_payload, second_payload = asyncio.run(scenario())

    first_item = first_payload["data"]["artifacts"][0]
    assert first_item["success"] is True
    assert first_item["overwritten"] is False
    second_item = second_payload["data"]["artifacts"][0]
    assert second_item["success"] is True
    assert second_item["overwritten"] is True
    assert probe_media(destination / "episode.mp4").video_codec == "h264"


def test_export_creates_no_asset_rows(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """Exported files are never tracked as Asset rows (ADR-0018)."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, list[tuple[str, str]]]:
        async with _client(settings) as client:
            rendered = _render_real_mp4(tmp_path, make_sample_video)
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, rendered)
            _seed_subtitle_assets(video_id, tmp_path / "media_export")
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": _ALL_ARTIFACTS,
                },
            )
            with session_scope() as session:
                assets = SqliteVideoRepository(session).list_assets(video_id)
        return response.status_code, [
            (asset.asset_type, asset.file_path) for asset in assets
        ]

    status_code, assets = asyncio.run(scenario())

    assert status_code == 200
    # Exactly the six seeded subtitle rows survive — nothing was added.
    assert len(assets) == 6
    assert {asset_type for asset_type, _path in assets} == {"subtitle"}
    for _asset_type, file_path in assets:
        assert not file_path.startswith(str(destination))


# -- POST /videos/{id}/export: partial success (ADR-0009 posture) ------------


def test_export_missing_subtitle_file_fails_only_that_artifact(
    settings: Settings, tmp_path: Path, make_sample_video: Callable[..., Path]
) -> None:
    """A missing mode file fails the srt artifact; mp4 and vtt still land."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            rendered = _render_real_mp4(tmp_path, make_sample_video)
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, rendered)
            export_dir = tmp_path / "media_export"
            _seed_subtitle_assets(video_id, export_dir)
            (export_dir / "khmer.srt").unlink()  # the Asset row remains
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": ["mp4", "srt", "vtt"],
                    "subtitle_mode": "khmer",
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    by_artifact = {
        item["artifact"]: item for item in payload["data"]["artifacts"]
    }
    assert by_artifact["mp4"]["success"] is True
    assert by_artifact["vtt"]["success"] is True
    srt = by_artifact["srt"]
    assert srt["success"] is False
    assert srt["reason"] == "no subtitle file exists for the requested mode"
    assert not (destination / "episode.khmer.srt").exists()
    assert (destination / "episode.khmer.vtt").is_file()
    assert (destination / "episode.mp4").is_file()


def test_export_missing_rendered_file_fails_only_media_artifacts(
    settings: Settings, tmp_path: Path
) -> None:
    """A completed render row with a vanished file fails media, not subtitles."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            _seed_render_job(video_id, tmp_path / "vanished.mp4")
            _seed_subtitle_assets(video_id, tmp_path / "media_export")
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": ["mp4", "vtt"],
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    by_artifact = {
        item["artifact"]: item for item in payload["data"]["artifacts"]
    }
    mp4 = by_artifact["mp4"]
    assert mp4["success"] is False
    assert mp4["reason"] == "rendered video file is missing"
    assert not (destination / "episode.mp4").exists()
    assert by_artifact["vtt"]["success"] is True
    assert (destination / "episode.khmer.vtt").is_file()


# -- POST /videos/{id}/export: request-level failures ------------------------


def test_export_without_completed_render_returns_export_not_ready(
    settings: Settings, tmp_path: Path
) -> None:
    """No completed render — an incomplete row does not count — is a 409."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            _seed_render_job(
                video_id, tmp_path / "rendered.mp4", completed=False
            )
            response = await client.post(
                f"/api/v1/videos/{video_id}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": ["mp4"],
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 409
    assert payload == {
        "success": False,
        "error": {
            "code": "EXPORT_NOT_READY",
            "message": "The video has no completed render to export yet.",
            "recoverable": True,
        },
    }


def test_export_unknown_video_returns_not_found(
    settings: Settings, tmp_path: Path
) -> None:
    """An unknown video id returns 404 ``VIDEO_NOT_FOUND``."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.post(
                f"/api/v1/videos/{uuid4()}/export",
                json={
                    "destination_path": str(destination),
                    "artifacts": ["mp4"],
                },
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "VIDEO_NOT_FOUND"


def test_export_rejects_invalid_destinations(
    settings: Settings, tmp_path: Path
) -> None:
    """Relative, missing, file, traversal, and unwritable destinations 422."""
    file_destination = tmp_path / "not_a_directory.txt"
    file_destination.write_text("content", encoding="utf-8")
    readonly = tmp_path / "readonly"
    readonly.mkdir()
    readonly.chmod(0o555)
    rejected_destinations = [
        "exports/output",  # relative
        str(tmp_path / "missing"),  # nonexistent
        str(file_destination),  # a file, not a directory
        str(tmp_path / "sub" / ".." / "exports"),  # traversal segments
        str(readonly),  # unwritable
    ]

    async def scenario() -> list[tuple[int, dict[str, Any]]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            outcomes: list[tuple[int, dict[str, Any]]] = []
            for destination in rejected_destinations:
                response = await client.post(
                    f"/api/v1/videos/{video_id}/export",
                    json={
                        "destination_path": destination,
                        "artifacts": ["mp4"],
                    },
                )
                outcomes.append((response.status_code, response.json()))
        return outcomes

    try:
        outcomes = asyncio.run(scenario())
    finally:
        readonly.chmod(0o755)

    for status_code, payload in outcomes:
        assert status_code == 422
        assert payload["error"]["code"] == "EXPORT_DESTINATION_INVALID"
        assert payload["error"]["recoverable"] is True


def test_export_rejects_unknown_artifact_and_empty_list(
    settings: Settings, tmp_path: Path
) -> None:
    """An unknown artifact name or an empty list fails Pydantic validation."""
    destination = tmp_path / "exports"
    destination.mkdir()

    async def scenario() -> list[tuple[int, dict[str, Any]]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            outcomes: list[tuple[int, dict[str, Any]]] = []
            for artifacts in (["gif"], []):
                response = await client.post(
                    f"/api/v1/videos/{video_id}/export",
                    json={
                        "destination_path": str(destination),
                        "artifacts": artifacts,
                    },
                )
                outcomes.append((response.status_code, response.json()))
        return outcomes

    outcomes = asyncio.run(scenario())

    for status_code, payload in outcomes:
        assert status_code == 422
        assert payload["error"]["code"] == "VALIDATION_ERROR"
