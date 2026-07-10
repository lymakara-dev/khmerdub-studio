"""``cleanup_derived_media`` tests (Phase 17 WP-2, ADR-0017).

This is the phase's highest-risk surface — it deletes files, and
ADR-0017's Risks section mandates that "tests must prove a
live-referenced file survives every cleanup scenario." Uses a real,
migrated, temp-file SQLite database and real files on disk, exactly
like ``test_stage_workers.py``: the keep-set is resolved from genuine
``Asset``/``RenderJob``/``TtsOutput`` rows and every assertion checks
the real filesystem (byte-identical survival for live files, genuine
absence for orphans) — never mocks of the deletion itself.
"""

import logging
from collections.abc import Generator
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from backend.app.application.commands.media import cleanup_derived_media
from backend.app.config import Settings
from backend.app.domain.entities.job import Job, RenderJob
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.transcript import Transcript, TranscriptSegment
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.domain.entities.video import Asset, Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteProjectRepository,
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
def database(tmp_path: Path) -> Generator[Settings]:
    """Initialize an isolated migrated database per test.

    ``data_directory`` matches the top-level ``conftest.py``'s
    ``_isolated_process_settings`` fixture (both anchor to the same
    per-test ``tmp_path``), which is what isolates the process-wide
    cached ``get_settings()`` that ``application.commands.media`` calls
    directly.
    """
    database_path = tmp_path / "cleanup.sqlite3"
    settings = Settings(
        database_url=f"sqlite:///{database_path}",
        data_directory=tmp_path / "data",
    )
    initialize_database(settings)
    yield settings
    dispose_database()


def _seed_video_row(tmp_path: Path) -> UUID:
    """Persist a project and one video, returning the video's id."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"source-bytes")
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename=source.name,
                source_path=str(source),
                width=64,
                height=48,
                fps=10.0,
                duration_ms=1_000,
                video_codec="h264",
                audio_codec="aac",
                checksum="abc123",
            )
        )
        return video.id


def _media_dir(tmp_path: Path, video_id: UUID) -> Path:
    """Return the per-video media directory under the test data dir."""
    return tmp_path / "data" / "media" / str(video_id)


def _seed_asset(video_id: UUID, asset_type: str, path: Path) -> None:
    """Persist one ``Asset`` row pointing at a real file."""
    with session_scope() as session:
        SqliteVideoRepository(session).save_asset(
            Asset(video_id=video_id, asset_type=asset_type, file_path=str(path))
        )


def _seed_transcript_with_segments(
    video_id: UUID, specs: list[tuple[int, int, str]]
) -> tuple[UUID, list[TranscriptSegment]]:
    """Persist a transcript with ordered segments, returning both."""
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcript = repository.save(
            Transcript(
                video_id=video_id,
                provider="fake-speech",
                language="en",
                raw_json="{}",
            )
        )
        repository.add_segments(
            [
                TranscriptSegment(
                    transcript_id=transcript.id,
                    sequence=sequence,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=text,
                    speaker_id=None,
                )
                for sequence, (start_ms, end_ms, text) in enumerate(specs)
            ]
        )
        segments = repository.list_segments(transcript.id)
    return transcript.id, segments


def _seed_tts_output_row(
    transcript_id: UUID, segment: TranscriptSegment, audio_path: Path
) -> TtsOutput:
    """Persist a Translation + TtsOutput whose ``audio_path`` is ``audio_path``."""
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        translation = repository.save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment.id,
                source_text=segment.text,
                translated_text=f"khmer-{segment.text}",
                provider="fake-translation",
            )
        )
        return repository.save_tts_output(
            TtsOutput(
                translation_id=translation.id,
                audio_path=str(audio_path),
                duration_ms=400,
                checksum="fake-sha",
            )
        )


def _seed_completed_job(video_id: UUID) -> UUID:
    """Persist a completed rendering-stage Job, returning its id."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.COMPLETED.value,
                stage=Stage.RENDERING.value,
            )
        )
        return job.id


def _seed_render_job_row(job_id: UUID, output_path: Path) -> None:
    """Persist one completed RenderJob row pointing at ``output_path``."""
    with session_scope() as session:
        SqliteJobRepository(session).save_render_job(
            RenderJob(
                job_id=job_id,
                encoder="libx264",
                preset="standard",
                output_path=str(output_path),
                completed=True,
                render_duration_ms=100,
            )
        )


def _seed_full_media_tree(
    tmp_path: Path,
) -> tuple[UUID, dict[str, Path], dict[str, Path]]:
    """Seed the ADR-0017 disjointness scenario: every live file + every orphan.

    Live (all referenced by current DB rows): thumbnail/audio/waveform
    assets, one aligned TtsOutput WAV per segment under
    ``audio_alignment/``, and a completed RenderJob MP4 under
    ``rendering/``. Orphans (referenced by nothing): the superseded
    ``tts/`` WAV for each segment, a stray ``.stretched.wav``, and a
    prior run's ``rendering/*.dub.wav`` + ``*.filter_complex``.
    """
    video_id = _seed_video_row(tmp_path)
    media_dir = _media_dir(tmp_path, video_id)
    for subdirectory in ("tts", "audio_alignment", "rendering"):
        (media_dir / subdirectory).mkdir(parents=True)

    live: dict[str, Path] = {}
    for label, relative, asset_type in (
        ("thumbnail", "thumbnail.jpg", "thumbnail"),
        ("audio", "audio.wav", "audio"),
        ("waveform", "waveform.json", "waveform"),
    ):
        path = media_dir / relative
        path.write_bytes(f"live-{label}".encode())
        _seed_asset(video_id, asset_type, path)
        live[label] = path

    transcript_id, segments = _seed_transcript_with_segments(
        video_id, [(0, 500, "one"), (500, 1_000, "two")]
    )
    for index, segment in enumerate(segments):
        aligned = media_dir / "audio_alignment" / f"{segment.id}.wav"
        aligned.write_bytes(f"live-aligned-{index}".encode())
        _seed_tts_output_row(transcript_id, segment, aligned)
        live[f"aligned-{index}"] = aligned

    job_id = _seed_completed_job(video_id)
    output_path = media_dir / "rendering" / f"{job_id}.mp4"
    output_path.write_bytes(b"live-render-output")
    _seed_render_job_row(job_id, output_path)
    live["render-output"] = output_path

    orphans: dict[str, Path] = {
        "superseded-tts-0": media_dir / "tts" / f"{segments[0].id}.wav",
        "superseded-tts-1": media_dir / "tts" / f"{segments[1].id}.wav",
        "stray-stretched": (
            media_dir / "audio_alignment" / f"{segments[0].id}.stretched.wav"
        ),
        "prior-run-dub": media_dir / "rendering" / f"{uuid4()}.dub.wav",
        "prior-run-filter": media_dir / "rendering" / f"{uuid4()}.filter_complex",
    }
    for label, path in orphans.items():
        path.write_bytes(f"orphan-{label}".encode())

    return video_id, live, orphans


def test_cleanup_disjointness_proof_live_files_survive_only_orphans_removed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """THE disjointness proof (ADR-0017 Risks).

    Against a fully-populated media tree, EVERY live-referenced file
    survives byte-identical and ONLY the pattern-matched orphans are
    removed — the delete-set is provably disjoint from the keep-set.
    """
    video_id, live, orphans = _seed_full_media_tree(tmp_path)
    live_bytes_before = {label: path.read_bytes() for label, path in live.items()}

    with caplog.at_level(logging.INFO):
        cleanup_derived_media(video_id)

    for label, path in live.items():
        assert path.is_file(), f"live file {label} was deleted"
        assert path.read_bytes() == live_bytes_before[label], (
            f"live file {label} was modified"
        )
    for label, path in orphans.items():
        assert not path.exists(), f"orphan {label} survived"
    assert any(
        f"Derived-media cleanup for video {video_id}: removed=5 kept=0 failed=0"
        in record.getMessage()
        for record in caplog.records
    )


def test_keep_set_wins_over_tts_pattern_for_unaligned_tts_output(
    tmp_path: Path,
) -> None:
    """A TtsOutput still pointing INTO ``tts/`` (alignment never ran) is kept.

    The graceful-degrade proof: segment one's alignment never happened,
    so its live ``TtsOutput.audio_path`` still points at ``tts/<segment>.
    wav`` — a file the tts/*.wav pattern WOULD match. The keep-set must
    protect it while the genuinely superseded ``tts/`` WAV of the
    aligned segment two is removed.
    """
    video_id = _seed_video_row(tmp_path)
    media_dir = _media_dir(tmp_path, video_id)
    (media_dir / "tts").mkdir(parents=True)
    (media_dir / "audio_alignment").mkdir()
    transcript_id, segments = _seed_transcript_with_segments(
        video_id, [(0, 500, "unaligned"), (500, 1_000, "aligned")]
    )

    unaligned_tts_wav = media_dir / "tts" / f"{segments[0].id}.wav"
    unaligned_tts_wav.write_bytes(b"live-unaligned-tts")
    _seed_tts_output_row(transcript_id, segments[0], unaligned_tts_wav)

    aligned_wav = media_dir / "audio_alignment" / f"{segments[1].id}.wav"
    aligned_wav.write_bytes(b"live-aligned")
    _seed_tts_output_row(transcript_id, segments[1], aligned_wav)
    superseded_tts_wav = media_dir / "tts" / f"{segments[1].id}.wav"
    superseded_tts_wav.write_bytes(b"orphan-superseded")

    cleanup_derived_media(video_id)

    assert unaligned_tts_wav.is_file()
    assert unaligned_tts_wav.read_bytes() == b"live-unaligned-tts"
    assert aligned_wav.is_file()
    assert aligned_wav.read_bytes() == b"live-aligned"
    assert not superseded_tts_wav.exists()


def test_preserve_intermediate_media_skips_cleanup_entirely(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """``preserve_intermediate_media=True`` deletes nothing (part 09 debugging)."""
    video_id, live, orphans = _seed_full_media_tree(tmp_path)
    preserve_settings = Settings(
        data_directory=tmp_path / "data", preserve_intermediate_media=True
    )
    monkeypatch.setattr(
        "backend.app.application.commands.media.get_settings",
        lambda: preserve_settings,
    )

    with caplog.at_level(logging.INFO):
        cleanup_derived_media(video_id)

    for path in live.values():
        assert path.is_file()
    for label, path in orphans.items():
        assert path.is_file(), f"orphan {label} was deleted despite preserve flag"
    assert any(
        "preserve_intermediate_media is enabled" in record.getMessage()
        for record in caplog.records
    )


def test_unlink_failure_is_swallowed_logged_and_cleanup_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One failing unlink is logged and swallowed; the sweep still finishes.

    The blocked orphan sorts FIRST among the candidates, so its failure
    happens before the second orphan's removal — proving the loop
    genuinely continues past a failure rather than aborting.
    """
    video_id = _seed_video_row(tmp_path)
    media_dir = _media_dir(tmp_path, video_id)
    (media_dir / "tts").mkdir(parents=True)
    blocked = media_dir / "tts" / "aaa-blocked.wav"
    blocked.write_bytes(b"orphan-blocked")
    removable = media_dir / "tts" / "zzz-removable.wav"
    removable.write_bytes(b"orphan-removable")

    original_unlink = Path.unlink

    def flaky_unlink(self: Path, missing_ok: bool = False) -> None:
        if self.name == "aaa-blocked.wav":
            raise PermissionError(13, "Permission denied")
        original_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", flaky_unlink)

    with caplog.at_level(logging.INFO):
        cleanup_derived_media(video_id)  # must not raise

    assert blocked.is_file()
    assert not removable.exists()
    assert any(
        "could not remove" in record.getMessage()
        and record.levelno == logging.WARNING
        for record in caplog.records
    )
    assert any(
        "removed=1 kept=0 failed=1" in record.getMessage()
        for record in caplog.records
    )


def test_missing_media_directory_is_a_noop(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A video with no media directory at all is a logged no-op, never an error."""
    video_id = _seed_video_row(tmp_path)  # media directory never created

    with caplog.at_level(logging.INFO):
        cleanup_derived_media(video_id)  # must not raise

    assert any(
        "no media directory" in record.getMessage() for record in caplog.records
    )


def test_unknown_video_with_no_rows_is_a_noop(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An id with no database rows and no directory is a no-op, never an error."""
    with caplog.at_level(logging.INFO):
        cleanup_derived_media(uuid4())  # must not raise

    assert any(
        "no media directory" in record.getMessage() for record in caplog.records
    )


def test_symlink_candidate_is_skipped_and_its_target_never_deleted(
    tmp_path: Path,
) -> None:
    """A symlinked pattern match is skipped outright — never followed.

    The link's name matches the ``rendering/*.dub.wav`` delete pattern
    but its target lives OUTSIDE the video's media directory: neither
    the link nor (crucially) the target may be touched.
    """
    video_id = _seed_video_row(tmp_path)
    media_dir = _media_dir(tmp_path, video_id)
    (media_dir / "rendering").mkdir(parents=True)
    precious = tmp_path / "precious.wav"
    precious.write_bytes(b"precious-bytes")
    link = media_dir / "rendering" / "legacy.dub.wav"
    link.symlink_to(precious)

    cleanup_derived_media(video_id)

    assert precious.is_file()
    assert precious.read_bytes() == b"precious-bytes"
    assert link.is_symlink()
