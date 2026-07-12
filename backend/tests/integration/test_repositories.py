"""Repository-layer integration tests against a migrated SQLite database."""

from collections.abc import Generator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import Settings
from backend.app.domain.entities import (
    Asset,
    CacheEntry,
    Job,
    LogEntry,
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
from backend.app.infrastructure.database.repositories import (
    SqliteCacheRepository,
    SqliteJobRepository,
    SqliteLogRepository,
    SqliteProjectRepository,
    SqliteSettingsRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import (
    dispose_database,
    initialize_database,
    session_scope,
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[None]:
    """Initialize an isolated migrated database for each test."""
    database_path = tmp_path / "application.sqlite3"
    settings = Settings(database_url=f"sqlite:///{database_path}")
    initialize_database(settings)
    yield
    dispose_database()


def _project(name: str = "Demo") -> Project:
    """Return a persistable project entity."""
    return Project(name=name, root_path="/projects/demo")


def _video(project_id: UUID, checksum: str = "abc123") -> Video:
    """Return a persistable video entity for the supplied project."""
    return Video(
        project_id=project_id,
        filename="episode.mp4",
        source_path="/projects/demo/episode.mp4",
        width=1920,
        height=1080,
        fps=29.97,
        duration_ms=90_000,
        video_codec="h264",
        checksum=checksum,
        audio_codec="aac",
    )


def _count(session: Session, model: type[Base]) -> int:
    """Return the number of rows stored for the supplied model."""
    return int(
        session.execute(select(func.count()).select_from(model)).scalar_one()
    )


def _seed_full_tree() -> dict[str, UUID]:
    """Persist one row in every table and return the created identifiers."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(_project())
        video = SqliteVideoRepository(session).save(_video(project.id))
        SqliteVideoRepository(session).save_asset(
            Asset(video_id=video.id, asset_type="thumbnail", file_path="/t.png")
        )
        jobs = SqliteJobRepository(session)
        job = jobs.save(Job(video_id=video.id, status="running", stage="transcribe"))
        jobs.save_checkpoint(StageCheckpoint(job_id=job.id, stage="transcribe"))
        jobs.save_render_job(
            RenderJob(job_id=job.id, encoder="nvenc", preset="fast", output_path="/o")
        )
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.save(
            Transcript(
                video_id=video.id, provider="faster-whisper", language="en",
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
                    sequence=index,
                    start_ms=index * 1_000,
                    end_ms=index * 1_000 + 900,
                    text=f"segment {index}",
                    speaker_id=speaker.id,
                )
                for index in range(2)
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
        settings = SqliteSettingsRepository(session)
        settings.set("render.encoder", "nvenc", "string", project_id=project.id)
        settings.set("appearance.theme", "dark", "string")
        return {"project": project.id, "video": video.id, "job": job.id}


def test_project_round_trip_and_update() -> None:
    """Saving twice with one identifier updates the single stored row."""
    project = _project()
    with session_scope() as session:
        SqliteProjectRepository(session).save(project)

    with session_scope() as session:
        repository = SqliteProjectRepository(session)
        stored = repository.get(project.id)
        assert stored is not None
        assert stored.name == "Demo"
        assert stored.created_at is not None
        repository.save(
            Project(name="Renamed", root_path=stored.root_path, id=project.id)
        )

    with session_scope() as session:
        repository = SqliteProjectRepository(session)
        renamed = repository.get(project.id)
        assert renamed is not None
        assert renamed.name == "Renamed"
        assert len(repository.list_all()) == 1


def test_video_bulk_import_inserts_batch() -> None:
    """A bulk import persists every video in one atomic unit of work."""
    project = _project()
    with session_scope() as session:
        SqliteProjectRepository(session).save(project)
        SqliteVideoRepository(session).add_many(
            [_video(project.id, checksum=f"sum-{index}") for index in range(3)]
        )

    with session_scope() as session:
        imported = SqliteVideoRepository(session).list_for_project(project.id)
        assert len(imported) == 3
        assert {video.checksum for video in imported} == {"sum-0", "sum-1", "sum-2"}


def test_video_bulk_import_duplicate_checksum_rolls_back() -> None:
    """A duplicate checksum aborts the bulk import and keeps nothing."""
    project = _project()
    with session_scope() as session:
        SqliteProjectRepository(session).save(project)

    with pytest.raises(IntegrityError), session_scope() as session:
        SqliteVideoRepository(session).add_many(
            [_video(project.id, checksum="same"), _video(project.id, checksum="same")]
        )

    with session_scope() as session:
        assert SqliteVideoRepository(session).list_for_project(project.id) == []


def test_foreign_key_violation_surfaces_through_repository() -> None:
    """Saving a job for an unknown video raises an integrity error."""
    with pytest.raises(IntegrityError), session_scope() as session:
        SqliteJobRepository(session).save(
            Job(video_id=uuid4(), status="queued", stage="extract_audio")
        )


def test_unit_of_work_rolls_back_multi_write_failure() -> None:
    """A failing write rolls back every earlier write in the same scope."""
    project = _project()
    with pytest.raises(IntegrityError), session_scope() as session:
        SqliteProjectRepository(session).save(project)
        SqliteVideoRepository(session).save(_video(project.id))
        SqliteJobRepository(session).save(
            Job(video_id=uuid4(), status="queued", stage="extract_audio")
        )

    with session_scope() as session:
        assert SqliteProjectRepository(session).get(project.id) is None
        assert _count(session, models.Video) == 0


def test_settings_upsert_overwrites_duplicate_key() -> None:
    """Setting the same key twice keeps one row holding the latest value."""
    with session_scope() as session:
        repository = SqliteSettingsRepository(session)
        repository.set("appearance.theme", "dark", "string")
        repository.set("appearance.theme", "light", "string")

    with session_scope() as session:
        repository = SqliteSettingsRepository(session)
        stored = repository.get("appearance.theme")
        assert stored is not None
        assert stored.value == "light"
        assert len(repository.list_for_scope()) == 1


def test_settings_scopes_are_independent() -> None:
    """Global and project scopes store the same key independently."""
    project = _project()
    with session_scope() as session:
        SqliteProjectRepository(session).save(project)
        repository = SqliteSettingsRepository(session)
        repository.set("appearance.theme", "dark", "string")
        repository.set("appearance.theme", "light", "string", project_id=project.id)

    with session_scope() as session:
        repository = SqliteSettingsRepository(session)
        global_setting = repository.get("appearance.theme")
        scoped_setting = repository.get("appearance.theme", project_id=project.id)
        assert global_setting is not None
        assert global_setting.value == "dark"
        assert scoped_setting is not None
        assert scoped_setting.value == "light"

    with session_scope() as session:
        repository = SqliteSettingsRepository(session)
        repository.delete("appearance.theme", project_id=project.id)
        assert repository.get("appearance.theme", project_id=project.id) is None
        assert repository.get("appearance.theme") is not None


def test_transcript_segment_bulk_insert_preserves_sequence() -> None:
    """A batched segment insert stores and lists segments by sequence."""
    identifiers = _seed_full_tree()
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.list_for_video(identifiers["video"])[0]
        transcripts.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=sequence,
                    start_ms=sequence * 1_000,
                    end_ms=sequence * 1_000 + 900,
                    text=f"segment {sequence}",
                )
                for sequence in range(2, 52)
            ]
        )

    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.list_for_video(identifiers["video"])[0]
        segments = transcripts.list_segments(transcript.id)
        assert len(segments) == 52
        assert [segment.sequence for segment in segments] == list(range(52))


def test_translation_segment_id_round_trips() -> None:
    """A translation's segment_id round-trips through save/get/list (ADR-0013)."""
    identifiers = _seed_full_tree()
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.list_for_video(identifiers["video"])[0]
        segments = transcripts.list_segments(transcript.id)
        translations = SqliteTranslationRepository(session)

        existing = translations.list_for_transcript(transcript.id)
        assert len(existing) == 1
        assert existing[0].segment_id == segments[0].id

        translation = translations.save(
            Translation(
                transcript_id=transcript.id,
                segment_id=segments[1].id,
                source_text="world",
                translated_text="ពិភពលោក",
                provider="ollama",
            )
        )
        transcript_id, translation_id = transcript.id, translation.id
        second_segment_id = segments[1].id

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        fetched = translations.get(translation_id)
        assert fetched is not None
        assert fetched.segment_id == second_segment_id
        assert len(translations.list_for_transcript(transcript_id)) == 2


def test_translation_duplicate_segment_id_rejected() -> None:
    """Two translations for one segment violate ``uq_translations_segment_id``."""
    identifiers = _seed_full_tree()
    with pytest.raises(IntegrityError), session_scope() as session:
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.list_for_video(identifiers["video"])[0]
        segments = transcripts.list_segments(transcript.id)
        translations = SqliteTranslationRepository(session)
        translations.save(
            Translation(
                transcript_id=transcript.id,
                segment_id=segments[0].id,  # already used by the seeded translation
                source_text="duplicate",
                translated_text="ស្ទួន",
                provider="ollama",
            )
        )


def test_translation_delete_for_transcript_removes_all_and_is_idempotent() -> None:
    """delete_for_transcript clears every translation; a no-op when there are none."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(_project())
        video = SqliteVideoRepository(session).save(_video(project.id))
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.save(
            Transcript(
                video_id=video.id,
                provider="faster-whisper",
                language="en",
                raw_json="{}",
            )
        )
        segments = transcripts.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=index,
                    start_ms=index * 1_000,
                    end_ms=index * 1_000 + 900,
                    text=f"segment {index}",
                )
                for index in range(2)
            ]
        )
        translations = SqliteTranslationRepository(session)
        for segment in segments:
            translations.save(
                Translation(
                    transcript_id=transcript.id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text="បកប្រែ",
                    provider="ollama",
                )
            )
        transcript_id = transcript.id

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        assert len(translations.list_for_transcript(transcript_id)) == 2
        translations.delete_for_transcript(transcript_id)
        assert translations.list_for_transcript(transcript_id) == []

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        translations.delete_for_transcript(transcript_id)  # no-op, nothing left
        assert translations.list_for_transcript(transcript_id) == []


def test_translation_delete_tts_outputs_for_translation_removes_only_that_one() -> None:
    """delete_tts_outputs_for_translation clears one translation's audio only."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(_project())
        video = SqliteVideoRepository(session).save(_video(project.id))
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.save(
            Transcript(
                video_id=video.id,
                provider="faster-whisper",
                language="en",
                raw_json="{}",
            )
        )
        segments = transcripts.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=index,
                    start_ms=index * 1_000,
                    end_ms=index * 1_000 + 900,
                    text=f"segment {index}",
                )
                for index in range(2)
            ]
        )
        translations = SqliteTranslationRepository(session)
        saved = [
            translations.save(
                Translation(
                    transcript_id=transcript.id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text="បកប្រែ",
                    provider="ollama",
                )
            )
            for segment in segments
        ]
        for translation in saved:
            translations.save_tts_output(
                TtsOutput(
                    translation_id=translation.id,
                    audio_path=f"/tmp/{translation.id}.wav",
                    duration_ms=1_000,
                    checksum="deadbeef",
                )
            )
        target_id, other_id = saved[0].id, saved[1].id

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        assert len(translations.list_tts_outputs(target_id)) == 1
        assert len(translations.list_tts_outputs(other_id)) == 1
        translations.delete_tts_outputs_for_translation(target_id)
        assert translations.list_tts_outputs(target_id) == []
        assert len(translations.list_tts_outputs(other_id)) == 1

    with session_scope() as session:
        translations = SqliteTranslationRepository(session)
        translations.delete_tts_outputs_for_translation(target_id)  # no-op
        assert translations.list_tts_outputs(target_id) == []


def test_speaker_duplicate_label_rejected() -> None:
    """Two speakers with one label in one transcript violate uniqueness."""
    identifiers = _seed_full_tree()
    with pytest.raises(IntegrityError), session_scope() as session:
        transcripts = SqliteTranscriptRepository(session)
        transcript = transcripts.list_for_video(identifiers["video"])[0]
        transcripts.save_speaker(
            Speaker(transcript_id=transcript.id, label="SPEAKER_00")
        )


def test_checkpoint_write_and_lookup() -> None:
    """Checkpoint writes commit atomically and resume lookups find them."""
    identifiers = _seed_full_tree()
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        checkpoint = repository.get_checkpoint(identifiers["job"], "transcribe")
        assert checkpoint is not None
        repository.save_checkpoint(
            StageCheckpoint(
                job_id=checkpoint.job_id,
                stage=checkpoint.stage,
                completed=True,
                duration_ms=1_500,
                id=checkpoint.id,
            )
        )

    with session_scope() as session:
        repository = SqliteJobRepository(session)
        updated = repository.get_checkpoint(identifiers["job"], "transcribe")
        assert updated is not None
        assert updated.completed is True
        assert updated.duration_ms == 1_500
        assert len(repository.list_checkpoints(identifiers["job"])) == 1


def test_project_delete_removes_entire_subtree() -> None:
    """Deleting a project removes every dependent row in restrict order."""
    identifiers = _seed_full_tree()
    with session_scope() as session:
        SqliteProjectRepository(session).delete(identifiers["project"])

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
    ]
    with session_scope() as session:
        for model in dependent_models:
            assert _count(session, model) == 0
        # Project-scoped settings are removed; global settings survive.
        settings = SqliteSettingsRepository(session)
        assert settings.list_for_scope(project_id=identifiers["project"]) == []
        assert settings.get("appearance.theme") is not None


def test_video_delete_keeps_parent_project() -> None:
    """Deleting a video removes its subtree but keeps the project."""
    identifiers = _seed_full_tree()
    with session_scope() as session:
        SqliteVideoRepository(session).delete(identifiers["video"])

    with session_scope() as session:
        assert SqliteProjectRepository(session).get(identifiers["project"]) is not None
        assert _count(session, models.Video) == 0
        assert _count(session, models.Job) == 0
        assert _count(session, models.Transcript) == 0
        assert _count(session, models.Asset) == 0


def test_cache_entry_upsert_by_key() -> None:
    """Saving the same cache key twice keeps one refreshed row."""
    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        repository.save(
            CacheEntry(cache_key="k1", cache_type="transcript", checksum="a")
        )
        repository.save(
            CacheEntry(cache_key="k1", cache_type="transcript", checksum="b")
        )

    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        stored = repository.get_by_key("k1")
        assert stored is not None
        assert stored.checksum == "b"
        assert _count(session, models.CacheEntry) == 1
        repository.delete("k1")
        assert repository.get_by_key("k1") is None


def test_cache_entry_payload_round_trip() -> None:
    """A saved payload (ADR-0020 WP-2) is retrievable unchanged.

    ``payload`` is the additive column this phase adds to the Phase 4
    ``cache_entries`` table — this proves the repository actually
    persists and returns it, not just the pre-existing key/type/
    checksum/expiry columns ``test_cache_entry_upsert_by_key`` covers.
    """
    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        repository.save(
            CacheEntry(
                cache_key="phrase-1",
                cache_type="translation",
                provider="fake-translation",
                payload="translated phrase",
            )
        )

    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        stored = repository.get_by_key("phrase-1")
        assert stored is not None
        assert stored.payload == "translated phrase"

    with session_scope() as session:
        repository = SqliteCacheRepository(session)
        repository.save(
            CacheEntry(
                cache_key="phrase-1",
                cache_type="translation",
                provider="fake-translation",
                payload="updated translated phrase",
            )
        )

    with session_scope() as session:
        stored = SqliteCacheRepository(session).get_by_key("phrase-1")
        assert stored is not None
        assert stored.payload == "updated translated phrase"
        assert _count(session, models.CacheEntry) == 1


def test_log_bulk_add_and_list_recent() -> None:
    """Batched log writes persist and are listed newest first."""
    with session_scope() as session:
        repository = SqliteLogRepository(session)
        repository.add_many(
            [
                LogEntry(
                    severity="INFO",
                    category="queue",
                    source="worker",
                    message=f"event {index}",
                )
                for index in range(5)
            ]
        )
        repository.add(
            LogEntry(
                severity="ERROR", category="queue", source="worker", message="latest"
            )
        )

    with session_scope() as session:
        repository = SqliteLogRepository(session)
        recent = repository.list_recent(limit=3)
        assert len(recent) == 3
        assert recent[0].message == "latest"
        with pytest.raises(ValueError, match="limit"):
            repository.list_recent(limit=0)


def test_list_operations_avoid_n_plus_one_queries() -> None:
    """Each list operation issues exactly one SELECT (no lazy loading)."""
    identifiers = _seed_full_tree()
    statements: list[str] = []

    def record_statement(
        _connection: object, _cursor: object, statement: str, *_extra: object
    ) -> None:
        statements.append(statement)

    with session_scope() as session:
        engine = session.get_bind()
        event.listen(engine, "before_cursor_execute", record_statement)
        try:
            videos = SqliteVideoRepository(session).list_for_project(
                identifiers["project"]
            )
            transcripts = SqliteTranscriptRepository(session)
            transcript = transcripts.list_for_video(identifiers["video"])[0]
            segments = transcripts.list_segments(transcript.id)
        finally:
            event.remove(engine, "before_cursor_execute", record_statement)

    assert len(videos) == 1
    assert len(segments) == 2
    select_statements = [
        statement
        for statement in statements
        if statement.lstrip().upper().startswith("SELECT")
    ]
    # One query per list call: videos, transcripts, segments.
    assert len(select_statements) == 3
