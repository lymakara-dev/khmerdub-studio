"""Transcript endpoint integration tests (part 20 extension; ADR-0011/ADR-0012)."""

import asyncio
import base64
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient

from backend.app.config import Settings
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.transcript import (
    Speaker,
    Transcript,
    TranscriptSegment,
)
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.domain.entities.video import Video
from backend.app.infrastructure.database.repositories import (
    SqliteProjectRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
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


def _seed_transcript(
    video_id: UUID, provider: str = "faster-whisper", language: str = "en"
) -> Transcript:
    """Persist a transcript directly, linking it to ``video_id``."""
    with session_scope() as session:
        return SqliteTranscriptRepository(session).save(
            Transcript(
                video_id=video_id,
                provider=provider,
                language=language,
                raw_json='{"segments": []}',
                confidence=0.92,
            )
        )


def _seed_segments(transcript_id: UUID, count: int) -> list[TranscriptSegment]:
    """Persist ``count`` ordered segments for ``transcript_id``."""
    with session_scope() as session:
        return SqliteTranscriptRepository(session).add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript_id,
                    sequence=index,
                    start_ms=index * 1_000,
                    end_ms=index * 1_000 + 900,
                    text=f"segment {index}",
                    confidence=0.9,
                )
                for index in range(count)
            ]
        )


def _seed_speaker(
    transcript_id: UUID,
    label: str,
    estimated_gender: str | None = "female",
    confidence: float | None = 0.75,
) -> Speaker:
    """Persist a speaker directly, linking it to ``transcript_id``."""
    with session_scope() as session:
        return SqliteTranscriptRepository(session).save_speaker(
            Speaker(
                transcript_id=transcript_id,
                label=label,
                estimated_gender=estimated_gender,
                confidence=confidence,
            )
        )


def _seed_translation(
    transcript_id: UUID,
    segment_id: UUID,
    source_text: str = "hello",
    translated_text: str = "translated",
    provider: str = "ollama",
    reviewed: bool = False,
    glossary_version: str | None = None,
) -> Translation:
    """Persist a translation directly, linking it to ``transcript_id``."""
    with session_scope() as session:
        return SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment_id,
                source_text=source_text,
                translated_text=translated_text,
                provider=provider,
                reviewed=reviewed,
                glossary_version=glossary_version,
            )
        )


def _seed_tts_output(
    translation_id: UUID,
    file_path: Path,
    content: bytes,
    duration_ms: int = 1_500,
    checksum: str = "deadbeef",
) -> TtsOutput:
    """Write ``content`` to ``file_path`` and seed a matching TTS output row."""
    file_path.write_bytes(content)
    with session_scope() as session:
        return SqliteTranslationRepository(session).save_tts_output(
            TtsOutput(
                translation_id=translation_id,
                audio_path=str(file_path),
                duration_ms=duration_ms,
                checksum=checksum,
            )
        )


# -- GET /transcripts?video_id= (ADR-0011) -------------------------------


def test_list_transcripts_returns_videos_transcripts(
    settings: Settings, tmp_path: Path
) -> None:
    """A video with one transcript returns it."""

    async def scenario() -> tuple[int, dict[str, Any], str, str]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(
                "/api/v1/transcripts", params={"video_id": str(video_id)}
            )
        return (
            response.status_code,
            response.json(),
            str(transcript.id),
            str(transcript.video_id),
        )

    status_code, payload, transcript_id, video_id_str = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    assert len(payload["data"]) == 1
    data = payload["data"][0]
    assert data["id"] == transcript_id
    assert data["video_id"] == video_id_str
    assert data["provider"] == "faster-whisper"
    assert data["language"] == "en"
    assert data["confidence"] == 0.92
    assert "raw_json" not in data


def test_list_transcripts_returns_empty_list_when_none_generated(
    settings: Settings, tmp_path: Path
) -> None:
    """A video with zero transcripts returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            response = await client.get(
                "/api/v1/transcripts", params={"video_id": str(video_id)}
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_list_transcripts_unknown_video_returns_not_found(
    settings: Settings,
) -> None:
    """Listing transcripts for an unknown video returns 404 ``VIDEO_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(
                "/api/v1/transcripts", params={"video_id": str(uuid4())}
            )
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


def test_list_transcripts_requires_video_id_query_param(settings: Settings) -> None:
    """Omitting ``video_id`` fails request validation."""

    async def scenario() -> int:
        async with _client(settings) as client:
            response = await client.get("/api/v1/transcripts")
        return response.status_code

    status_code = asyncio.run(scenario())

    assert status_code == 422


# -- GET /transcripts/{id} (ADR-0011) -------------------------------------


def test_get_transcript_returns_stored_transcript_without_raw_json(
    settings: Settings, tmp_path: Path
) -> None:
    """A stored transcript is retrievable by id, and omits ``raw_json``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(f"/api/v1/transcripts/{transcript.id}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert set(data) == {"id", "video_id", "provider", "language", "confidence"}
    assert "raw_json" not in data
    assert data["provider"] == "faster-whisper"
    assert data["language"] == "en"
    assert data["confidence"] == 0.92


def test_get_missing_transcript_returns_not_found(settings: Settings) -> None:
    """Requesting an unknown transcript id returns 404 ``TRANSCRIPT_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/transcripts/{uuid4()}")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSCRIPT_NOT_FOUND",
            "message": "The requested transcript does not exist.",
            "recoverable": True,
        },
    }


# -- GET /transcripts/{id}/segments (ADR-0011) ----------------------------


def test_get_transcript_segments_returns_them_in_sequence_order(
    settings: Settings, tmp_path: Path
) -> None:
    """Segments come back ordered by sequence with their fields intact."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            _seed_segments(transcript.id, count=3)
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/segments"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert [segment["sequence"] for segment in data] == [0, 1, 2]
    assert data[1]["start_ms"] == 1_000
    assert data[1]["end_ms"] == 1_900
    assert data[1]["text"] == "segment 1"
    assert data[1]["confidence"] == 0.9
    assert data[1]["speaker_id"] is None
    for segment in data:
        assert UUID(segment["id"])


def test_get_transcript_segments_returns_empty_list_when_none_generated(
    settings: Settings, tmp_path: Path
) -> None:
    """A transcript with zero segments returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/segments"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_transcript_segments_unknown_transcript_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown transcript id returns 404 ``TRANSCRIPT_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/transcripts/{uuid4()}/segments")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload["error"]["code"] == "TRANSCRIPT_NOT_FOUND"


# -- GET /transcripts/{id}/speakers (ADR-0012) ----------------------------


def test_get_transcript_speakers_returns_them_in_label_order(
    settings: Settings, tmp_path: Path
) -> None:
    """Multiple speakers come back ordered by label with their fields intact."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            _seed_speaker(
                transcript.id, "SPEAKER_01", estimated_gender="male", confidence=0.6
            )
            _seed_speaker(
                transcript.id, "SPEAKER_00", estimated_gender=None, confidence=None
            )
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/speakers"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert [speaker["label"] for speaker in data] == ["SPEAKER_00", "SPEAKER_01"]
    assert data[0]["estimated_gender"] is None
    assert data[0]["confidence"] is None
    assert data[1]["estimated_gender"] == "male"
    assert data[1]["confidence"] == 0.6
    for speaker in data:
        assert UUID(speaker["id"])
        assert set(speaker) == {"id", "label", "estimated_gender", "confidence"}


def test_get_transcript_speakers_returns_empty_list_when_stage_not_run(
    settings: Settings, tmp_path: Path
) -> None:
    """A transcript with zero speakers returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/speakers"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_transcript_speakers_unknown_transcript_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown transcript id returns 404 ``TRANSCRIPT_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(f"/api/v1/transcripts/{uuid4()}/speakers")
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSCRIPT_NOT_FOUND",
            "message": "The requested transcript does not exist.",
            "recoverable": True,
        },
    }


# -- GET /transcripts/{id}/translations (ADR-0013) ------------------------


def test_get_transcript_translations_returns_them_with_fields_intact(
    settings: Settings, tmp_path: Path
) -> None:
    """Multiple translations come back with their fields intact."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=2)
            _seed_translation(
                transcript.id,
                segments[0].id,
                source_text="segment 0",
                translated_text="ការបកប្រែ 0",
                provider="ollama",
                reviewed=False,
                glossary_version="v1",
            )
            _seed_translation(
                transcript.id,
                segments[1].id,
                source_text="segment 1",
                translated_text="ការបកប្រែ 1",
                provider="ollama",
                reviewed=True,
                glossary_version=None,
            )
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/translations"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert len(data) == 2
    by_source = {item["source_text"]: item for item in data}
    first = by_source["segment 0"]
    assert first["translated_text"] == "ការបកប្រែ 0"
    assert first["provider"] == "ollama"
    assert first["reviewed"] is False
    assert first["glossary_version"] == "v1"
    second = by_source["segment 1"]
    assert second["translated_text"] == "ការបកប្រែ 1"
    assert second["reviewed"] is True
    assert second["glossary_version"] is None
    for item in data:
        assert UUID(item["id"])
        assert UUID(item["segment_id"])
        assert set(item) == {
            "id",
            "segment_id",
            "source_text",
            "translated_text",
            "provider",
            "reviewed",
            "glossary_version",
        }


def test_get_transcript_translations_returns_empty_list_when_stage_not_run(
    settings: Settings, tmp_path: Path
) -> None:
    """A transcript with zero translations returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/translations"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_transcript_translations_unknown_transcript_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown transcript id returns 404 ``TRANSCRIPT_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(
                f"/api/v1/transcripts/{uuid4()}/translations"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSCRIPT_NOT_FOUND",
            "message": "The requested transcript does not exist.",
            "recoverable": True,
        },
    }


# -- GET /transcripts/{id}/tts-outputs (ADR-0015) -------------------------


def test_get_transcript_tts_outputs_returns_them_with_fields_intact(
    settings: Settings, tmp_path: Path
) -> None:
    """Outputs round-trip as base64 of their raw WAV bytes, keyed by segment."""
    first_audio = b"RIFF....WAVEfake-audio-bytes-one"
    second_audio = b"RIFF....WAVEfake-audio-bytes-two"

    async def scenario() -> tuple[int, dict[str, Any], list[TranscriptSegment]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=2)
            first_translation = _seed_translation(
                transcript.id, segments[0].id, source_text="segment 0"
            )
            second_translation = _seed_translation(
                transcript.id, segments[1].id, source_text="segment 1"
            )
            _seed_tts_output(
                first_translation.id,
                tmp_path / "seg0.wav",
                first_audio,
                duration_ms=1_200,
            )
            _seed_tts_output(
                second_translation.id,
                tmp_path / "seg1.wav",
                second_audio,
                duration_ms=900,
            )
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return response.status_code, response.json(), segments

    status_code, payload, segments = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert len(data) == 2
    by_segment = {item["segment_id"]: item for item in data}
    assert set(by_segment) == {str(segments[0].id), str(segments[1].id)}
    first = by_segment[str(segments[0].id)]
    assert base64.b64decode(first["content_base64"]) == first_audio
    assert first["duration_ms"] == 1_200
    second = by_segment[str(segments[1].id)]
    assert base64.b64decode(second["content_base64"]) == second_audio
    assert second["duration_ms"] == 900
    for item in data:
        assert UUID(item["id"])
        assert set(item) == {"id", "segment_id", "duration_ms", "content_base64"}


def test_get_transcript_tts_outputs_returns_empty_list_when_stage_not_run(
    settings: Settings, tmp_path: Path
) -> None:
    """A transcript with zero TTS outputs returns an empty list, not an error."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload == {"success": True, "data": [], "meta": {}}


def test_get_transcript_tts_outputs_unknown_transcript_returns_not_found(
    settings: Settings,
) -> None:
    """An unknown transcript id returns 404 ``TRANSCRIPT_NOT_FOUND``."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.get(
                f"/api/v1/transcripts/{uuid4()}/tts-outputs"
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSCRIPT_NOT_FOUND",
            "message": "The requested transcript does not exist.",
            "recoverable": True,
        },
    }


def test_get_transcript_tts_outputs_skips_missing_audio_file(
    settings: Settings, tmp_path: Path
) -> None:
    """A TTS output whose audio file is missing on disk is skipped, not a 500."""

    async def scenario() -> tuple[int, dict[str, Any], list[TranscriptSegment], bytes]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=2)
            present_translation = _seed_translation(
                transcript.id, segments[0].id, source_text="segment 0"
            )
            missing_translation = _seed_translation(
                transcript.id, segments[1].id, source_text="segment 1"
            )
            present_audio = b"RIFF....WAVEfake-audio-bytes-present"
            _seed_tts_output(
                present_translation.id, tmp_path / "present.wav", present_audio
            )
            missing_path = tmp_path / "missing.wav"
            _seed_tts_output(missing_translation.id, missing_path, b"placeholder")
            missing_path.unlink()
            response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return response.status_code, response.json(), segments, present_audio

    status_code, payload, segments, present_audio = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert len(data) == 1
    assert data[0]["segment_id"] == str(segments[0].id)
    assert base64.b64decode(data[0]["content_base64"]) == present_audio


# -- PATCH /transcripts/translations/{id} (Phase 14 review workflow) ------


def test_update_translation_text_persists_and_leaves_reviewed_intact(
    settings: Settings, tmp_path: Path
) -> None:
    """Editing translated_text persists and leaves reviewed untouched."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(
                transcript.id,
                segments[0].id,
                translated_text="ការបកប្រែ",
                reviewed=True,
            )
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "ការបកប្រែថ្មី"},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    assert payload["success"] is True
    data = payload["data"]
    assert data["translated_text"] == "ការបកប្រែថ្មី"
    assert data["reviewed"] is True


def test_update_translation_reviewed_flag_only(
    settings: Settings, tmp_path: Path
) -> None:
    """Toggling reviewed alone leaves translated_text untouched."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(
                transcript.id, segments[0].id, translated_text="ដើម", reviewed=False
            )
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"reviewed": True},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 200
    data = payload["data"]
    assert data["translated_text"] == "ដើម"
    assert data["reviewed"] is True


def test_update_translation_text_deletes_existing_tts_output(
    settings: Settings, tmp_path: Path
) -> None:
    """Editing translated_text deletes that segment's stale TTS output."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            _seed_tts_output(translation.id, tmp_path / "out.wav", b"RIFF....WAVEfake")
            patch_response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "ការកែប្រែ"},
            )
            outputs_response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return patch_response.status_code, outputs_response.json()

    status_code, outputs_payload = asyncio.run(scenario())

    assert status_code == 200
    assert outputs_payload["data"] == []


def test_update_translation_reviewed_only_keeps_existing_tts_output(
    settings: Settings, tmp_path: Path
) -> None:
    """Toggling reviewed alone does not touch an existing TTS output."""

    async def scenario() -> dict[str, Any]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            _seed_tts_output(translation.id, tmp_path / "out.wav", b"RIFF....WAVEfake")
            await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"reviewed": True},
            )
            outputs_response = await client.get(
                f"/api/v1/transcripts/{transcript.id}/tts-outputs"
            )
        return outputs_response.json()

    outputs_payload = asyncio.run(scenario())

    assert len(outputs_payload["data"]) == 1


def test_update_translation_blank_text_returns_validation_error(
    settings: Settings, tmp_path: Path
) -> None:
    """A whitespace-only translated_text fails validation with 422."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            video_id = _seed_video(tmp_path)
            transcript = _seed_transcript(video_id)
            segments = _seed_segments(transcript.id, count=1)
            translation = _seed_translation(transcript.id, segments[0].id)
            response = await client.patch(
                f"/api/v1/transcripts/translations/{translation.id}",
                json={"translated_text": "   "},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 422
    assert payload["error"]["code"] == "VALIDATION_ERROR"


def test_update_translation_unknown_id_returns_not_found(settings: Settings) -> None:
    """An unknown translation id returns 404 TRANSLATION_NOT_FOUND."""

    async def scenario() -> tuple[int, dict[str, Any]]:
        async with _client(settings) as client:
            response = await client.patch(
                f"/api/v1/transcripts/translations/{uuid4()}",
                json={"reviewed": True},
            )
        return response.status_code, response.json()

    status_code, payload = asyncio.run(scenario())

    assert status_code == 404
    assert payload == {
        "success": False,
        "error": {
            "code": "TRANSLATION_NOT_FOUND",
            "message": "The requested translation does not exist.",
            "recoverable": True,
        },
    }
