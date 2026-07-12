"""Real stage-worker tests (Phase 8, ADR-0010; Phase 9, ADR-0011).

Uses a real, migrated, temp-file SQLite database exactly like
``test_scheduler.py`` and real tiny media rendered by ffmpeg at test time
(part 14, Test Data). Workers are invoked directly (not through the
``Scheduler``) so each test controls the job/video state precisely. The
``SpeechRecognitionWorker`` is exercised against a fake ``SpeechProvider``
with canned results — never a real model (part 08: "Testability through
mocks").
"""

import array
import asyncio
import json
import logging
import math
import subprocess
import wave
from collections.abc import Callable, Generator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from backend.app.config import Settings
from backend.app.domain.entities.cache import CacheEntry
from backend.app.domain.entities.job import Job, RenderJob
from backend.app.domain.entities.project import Project
from backend.app.domain.entities.transcript import Transcript, TranscriptSegment
from backend.app.domain.entities.translation import Translation, TtsOutput
from backend.app.domain.entities.video import Asset, Video
from backend.app.domain.value_objects.job_status import JobStatus
from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteCacheRepository,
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
from backend.app.infrastructure.ffmpeg.audio_extraction import AudioExtractionError
from backend.app.infrastructure.ffmpeg.encoder_detection import detect_video_encoder
from backend.app.infrastructure.ffmpeg.probe import probe_media
from backend.app.infrastructure.ffmpeg.render import VideoRenderError, render_video
from backend.app.infrastructure.filesystem.checksum import compute_sha256
from backend.app.providers.base import ProviderHealth, ProviderStatus
from backend.app.providers.diarization import (
    DiarizationProvider,
    DiarizationTurn,
    Gender,
    GenderEstimate,
)
from backend.app.providers.exceptions import (
    DiarizationUnavailableError,
    ModelUnavailableError,
    ProviderError,
    TranscriptionError,
    TranslationUnavailableError,
    TtsUnavailableError,
)
from backend.app.providers.speech import (
    SpeechProvider,
    TranscriptionResult,
    TranscriptionSegment,
)
from backend.app.providers.translation import TranslationProvider
from backend.app.providers.tts import SynthesizedAudio, TTSProvider
from backend.app.workers.audio_alignment_worker import AudioAlignmentWorker
from backend.app.workers.context import StageContext
from backend.app.workers.export_worker import ExportWorker
from backend.app.workers.extract_audio_worker import ExtractAudioWorker
from backend.app.workers.rendering_worker import RenderingWorker
from backend.app.workers.speaker_detection_worker import SpeakerDetectionWorker
from backend.app.workers.speech_recognition_worker import SpeechRecognitionWorker
from backend.app.workers.stage import StageOutcome, StageResult
from backend.app.workers.translation_worker import TranslationWorker, _cache_key
from backend.app.workers.tts_worker import TtsWorker
from backend.app.workers.validate_worker import ValidateWorker


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> Generator[Settings]:
    """Initialize an isolated migrated database per test.

    ``data_directory`` here matches the top-level ``conftest.py``'s
    ``_isolated_process_settings`` fixture (both anchor to the same
    per-test ``tmp_path``), which is what actually isolates the process-
    wide cached ``get_settings()`` that ``ExtractAudioWorker`` calls
    directly (ADR-0010: "read the directory from get_settings()").
    """
    database_path = tmp_path / "workers.sqlite3"
    settings = Settings(
        database_url=f"sqlite:///{database_path}",
        data_directory=tmp_path / "data",
    )
    initialize_database(settings)
    yield settings
    dispose_database()


def _seed_video(source_path: Path, *, audio_codec: str | None) -> UUID:
    """Persist a project and one video, returning the video's id."""
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename=source_path.name,
                source_path=str(source_path),
                width=64,
                height=48,
                fps=10.0,
                duration_ms=500,
                video_codec="h264",
                audio_codec=audio_codec,
                checksum="abc123",
            )
        )
        return video.id


def _seed_job(video_id: UUID, *, stage: Stage) -> UUID:
    """Persist a job for the video at the given stage, returning its id."""
    with session_scope() as session:
        job = SqliteJobRepository(session).save(
            Job(
                video_id=video_id,
                status=JobStatus.RUNNING.value,
                stage=stage.value,
            )
        )
        return job.id


def _make_context(job_id: UUID, stage: Stage) -> StageContext:
    """Build a minimal, no-op-progress ``StageContext`` for direct worker runs."""
    return StageContext(
        job_id=job_id,
        stage=stage,
        attempt=1,
        report_progress=lambda _fraction: None,
        is_cancelled=lambda: False,
    )


# -- ValidateWorker ---------------------------------------------------------


def test_validate_worker_completes_when_source_file_exists(tmp_path: Path) -> None:
    """A present, readable source file validates successfully."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    result = asyncio.run(
        ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
    )

    assert result.outcome is StageOutcome.COMPLETED
    assert result.error_code is None


def test_validate_worker_fails_when_source_file_missing(tmp_path: Path) -> None:
    """A deleted/missing source file fails non-retryably."""
    source = tmp_path / "missing.mp4"
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    result = asyncio.run(
        ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "SOURCE_FILE_MISSING"


def test_validate_worker_fails_when_source_file_unreadable(tmp_path: Path) -> None:
    """A present but unreadable source file fails non-retryably."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    source.chmod(0o000)
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.VALIDATE)

    try:
        result = asyncio.run(
            ValidateWorker().run(_make_context(job_id, Stage.VALIDATE))
        )
    finally:
        source.chmod(0o644)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "SOURCE_FILE_MISSING"


# -- ExtractAudioWorker ------------------------------------------------------


def test_extract_audio_worker_success_persists_audio_and_waveform_assets(
    database: Settings,
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
) -> None:
    """A video with an audio track gets ``audio`` and ``waveform`` assets."""
    source = make_sample_video(tmp_path / "clip.mp4", duration=0.5, with_audio=True)
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    assets_by_type = {asset.asset_type: asset for asset in assets}
    assert set(assets_by_type) == {"audio", "waveform"}

    media_dir = database.data_directory / "media" / str(video_id)
    audio_path = Path(assets_by_type["audio"].file_path)
    waveform_path = Path(assets_by_type["waveform"].file_path)
    assert audio_path == media_dir / "audio.wav"
    assert waveform_path == media_dir / "waveform.json"
    assert audio_path.is_file()
    payload = json.loads(waveform_path.read_text())
    assert payload["peaks"]


def test_extract_audio_worker_skips_when_no_audio_track(tmp_path: Path) -> None:
    """A video with no audio track completes with zero generated assets."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    assert assets == []


def test_extract_audio_worker_corrupt_media_reports_invalid_media(
    tmp_path: Path,
) -> None:
    """A corrupt/truncated source file fails with ``INVALID_MEDIA``."""
    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-real-video" * 20)
    video_id = _seed_video(corrupt, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


def test_extract_audio_worker_timeout_reports_timeout_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A subprocess timeout during extraction reports the ``TIMEOUT`` code."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXTRACT_AUDIO)

    def _raise_timeout(*_args: object, **_kwargs: object) -> None:
        raise AudioExtractionError("ffmpeg audio extraction timed out", timed_out=True)

    monkeypatch.setattr(
        "backend.app.workers.extract_audio_worker.extract_audio", _raise_timeout
    )

    result = asyncio.run(
        ExtractAudioWorker().run(_make_context(job_id, Stage.EXTRACT_AUDIO))
    )

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "TIMEOUT"


# -- SpeechRecognitionWorker --------------------------------------------------


class FakeSpeechProvider(SpeechProvider):
    """Returns canned results (one per call) or raises a canned error."""

    id = "fake-speech"
    name = "Fake Speech"

    def __init__(
        self,
        results: list[TranscriptionResult] | None = None,
        error: ProviderError | None = None,
    ) -> None:
        self._results = list(results or [])
        self._error = error

    async def initialize(self) -> None:
        """No-op: the fake has nothing to prepare."""

    async def health_check(self) -> ProviderHealth:
        """Report a healthy fake engine."""
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="0.0",
            model="fake",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        """No-op: the fake holds no resources."""

    async def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Return the next canned result, or raise the canned error."""
        if self._error is not None:
            raise self._error
        return self._results.pop(0)


def _canned_result(
    *,
    language: str = "en",
    segments: tuple[TranscriptionSegment, ...] | None = None,
) -> TranscriptionResult:
    """A small two-segment canned result (mean confidence 0.7)."""
    if segments is None:
        segments = (
            TranscriptionSegment(
                start_ms=0, end_ms=1_000, text="hello", confidence=0.8
            ),
            TranscriptionSegment(
                start_ms=1_000, end_ms=2_500, text="world", confidence=0.6
            ),
        )
    return TranscriptionResult(
        language=language,
        language_confidence=0.9,
        segments=segments,
        raw_json=json.dumps({"language": language}),
    )


def _seed_audio_asset(video_id: UUID, file_path: Path) -> None:
    """Persist an ``audio`` asset row pointing at ``file_path``."""
    with session_scope() as session:
        SqliteVideoRepository(session).save_asset(
            Asset(
                video_id=video_id,
                asset_type="audio",
                file_path=str(file_path),
            )
        )


def _seed_transcribable_video(tmp_path: Path) -> tuple[UUID, UUID]:
    """Seed a video + job + existing ``audio`` asset file, return their ids."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.SPEECH_RECOGNITION)
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"fake-wav-bytes")
    _seed_audio_asset(video_id, audio)
    return video_id, job_id


def _run_speech_worker(
    provider: SpeechProvider, job_id: UUID
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.SPEECH_RECOGNITION,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(SpeechRecognitionWorker(provider).run(context))
    return result, progress_calls


def test_speech_worker_persists_transcript_and_ordered_segments(
    tmp_path: Path,
) -> None:
    """A successful run persists one transcript with its ordered segments."""
    video_id, job_id = _seed_transcribable_video(tmp_path)
    provider = FakeSpeechProvider(results=[_canned_result()])

    result, progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        assert len(transcripts) == 1
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    assert transcript.provider == "fake-speech"
    assert transcript.language == "en"
    assert transcript.confidence == pytest.approx(0.7)
    assert transcript.raw_json == json.dumps({"language": "en"})
    assert [segment.sequence for segment in segments] == [0, 1]
    assert [segment.text for segment in segments] == ["hello", "world"]
    assert [(segment.start_ms, segment.end_ms) for segment in segments] == [
        (0, 1_000),
        (1_000, 2_500),
    ]
    assert all(segment.speaker_id is None for segment in segments)
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata["segments"] == 2
    assert metadata["language"] == "en"
    assert metadata["transcript_id"] == str(transcript.id)


def test_speech_worker_skips_when_no_audio_asset(tmp_path: Path) -> None:
    """A silent video (no ``audio`` asset) completes with no transcript."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.SPEECH_RECOGNITION)
    provider = FakeSpeechProvider(results=[_canned_result()])

    result, progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_speech_worker_fails_when_audio_asset_file_missing(
    tmp_path: Path,
) -> None:
    """An ``audio`` asset row whose file vanished fails non-retryably."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.SPEECH_RECOGNITION)
    _seed_audio_asset(video_id, tmp_path / "gone.wav")
    provider = FakeSpeechProvider(results=[_canned_result()])

    result, _progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_speech_worker_rerun_replaces_prior_transcript(tmp_path: Path) -> None:
    """A re-run deletes the prior transcript; only the new one survives."""
    video_id, job_id = _seed_transcribable_video(tmp_path)
    second_segments = (
        TranscriptionSegment(
            start_ms=100, end_ms=900, text="bonjour", confidence=0.5
        ),
    )
    provider = FakeSpeechProvider(
        results=[
            _canned_result(language="en"),
            _canned_result(language="fr", segments=second_segments),
        ]
    )

    first_result, _calls = _run_speech_worker(provider, job_id)
    second_result, _calls = _run_speech_worker(provider, job_id)

    assert first_result.outcome is StageOutcome.COMPLETED
    assert second_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        assert len(transcripts) == 1
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    assert transcript.language == "fr"
    assert transcript.confidence == pytest.approx(0.5)
    assert [segment.text for segment in segments] == ["bonjour"]


def test_speech_worker_persists_empty_transcript_when_no_speech(
    tmp_path: Path,
) -> None:
    """No speech found is a result: a transcript row with zero segments."""
    video_id, job_id = _seed_transcribable_video(tmp_path)
    provider = FakeSpeechProvider(
        results=[_canned_result(segments=())]
    )

    result, _progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        transcripts = repository.list_for_video(video_id)
        assert len(transcripts) == 1
        transcript = transcripts[0]
        segments = repository.list_segments(transcript.id)
    assert transcript.confidence is None
    assert segments == []


def test_speech_worker_maps_model_unavailable_to_provider_unavailable(
    tmp_path: Path,
) -> None:
    """A model load/download failure maps to retryable PROVIDER_UNAVAILABLE."""
    video_id, job_id = _seed_transcribable_video(tmp_path)
    provider = FakeSpeechProvider(
        error=ModelUnavailableError("model download failed")
    )

    result, _progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_speech_worker_maps_transcription_error_to_invalid_media(
    tmp_path: Path,
) -> None:
    """A transcription failure on the audio maps to INVALID_MEDIA."""
    video_id, job_id = _seed_transcribable_video(tmp_path)
    provider = FakeSpeechProvider(error=TranscriptionError("decode failed"))

    result, _progress_calls = _run_speech_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_speech_worker_fails_when_job_record_missing() -> None:
    """A missing job record fails non-retryably (invariant violation)."""
    provider = FakeSpeechProvider(results=[_canned_result()])

    result, _progress_calls = _run_speech_worker(provider, uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


# -- SpeakerDetectionWorker ----------------------------------------------------


class FakeDiarizationProvider(DiarizationProvider):
    """Returns canned turns/gender estimates, or raises canned errors.

    ``gender_by_ranges`` keys on the exact ``voiced_ranges`` tuple a call
    to ``estimate_gender`` receives (i.e. one label's full collected
    ranges) so a test can assert per-label gender wiring without the fake
    needing any notion of "which speaker is this" (mirroring the real
    provider's own range-only contract). ``raise_gender_for`` names one
    ranges tuple whose call raises, to exercise the per-speaker gender
    degrade path.
    """

    id = "fake-diarization"
    name = "Fake Diarization"

    def __init__(
        self,
        turns: tuple[DiarizationTurn, ...] = (),
        gender_by_ranges: dict[tuple[tuple[int, int], ...], GenderEstimate]
        | None = None,
        detect_error: ProviderError | None = None,
        raise_gender_for: tuple[tuple[int, int], ...] | None = None,
    ) -> None:
        self._turns = turns
        self._gender_by_ranges = gender_by_ranges or {}
        self._detect_error = detect_error
        self._raise_gender_for = raise_gender_for
        self.gender_calls: list[tuple[tuple[int, int], ...]] = []

    async def initialize(self) -> None:
        """No-op: the fake has nothing to prepare."""

    async def health_check(self) -> ProviderHealth:
        """Report a healthy fake engine."""
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="0.0",
            model="fake",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        """No-op: the fake holds no resources."""

    async def detect_speakers(self, audio_path: Path) -> tuple[DiarizationTurn, ...]:
        """Return the canned turns, or raise the canned detection error."""
        if self._detect_error is not None:
            raise self._detect_error
        return self._turns

    async def estimate_gender(
        self, audio_path: Path, voiced_ranges: tuple[tuple[int, int], ...]
    ) -> GenderEstimate:
        """Return the canned estimate for these ranges, or raise if marked."""
        self.gender_calls.append(voiced_ranges)
        if (
            self._raise_gender_for is not None
            and voiced_ranges == self._raise_gender_for
        ):
            raise RuntimeError("gender estimation blew up")
        return self._gender_by_ranges.get(
            voiced_ranges, GenderEstimate(gender=Gender.UNKNOWN, confidence=None)
        )


def _seed_transcript(
    video_id: UUID, segments: list[tuple[int, int, str]]
) -> UUID:
    """Persist a transcript with ordered ``(start_ms, end_ms, text)`` segments."""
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
                for sequence, (start_ms, end_ms, text) in enumerate(segments)
            ]
        )
    return transcript.id


_DEFAULT_SPEAKER_SEGMENTS: list[tuple[int, int, str]] = [
    (0, 1_000, "hello"),
    (1_000, 2_500, "world"),
]


def _seed_speaker_detectable_video(
    tmp_path: Path,
    segments: list[tuple[int, int, str]] | None = None,
    *,
    with_audio_asset: bool = True,
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + job + (optionally) audio asset + transcript+segments."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.SPEAKER_DETECTION)
    if with_audio_asset:
        audio = tmp_path / "audio.wav"
        audio.write_bytes(b"fake-wav-bytes")
        _seed_audio_asset(video_id, audio)
    transcript_id = _seed_transcript(
        video_id,
        _DEFAULT_SPEAKER_SEGMENTS if segments is None else segments,
    )
    return video_id, job_id, transcript_id


def _run_speaker_worker(
    provider: DiarizationProvider, job_id: UUID
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.SPEAKER_DETECTION,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(SpeakerDetectionWorker(provider).run(context))
    return result, progress_calls


def test_speaker_worker_persists_speakers_and_assigns_segments_by_midpoint(
    tmp_path: Path,
) -> None:
    """Two turns produce two speakers; segments land by midpoint overlap."""
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(tmp_path)
    turns = (
        DiarizationTurn(speaker_label="SPEAKER_00", start_ms=0, end_ms=1_000),
        DiarizationTurn(speaker_label="SPEAKER_01", start_ms=1_000, end_ms=2_500),
    )
    provider = FakeDiarizationProvider(
        turns=turns,
        gender_by_ranges={
            ((0, 1_000),): GenderEstimate(gender=Gender.MALE, confidence=0.9),
            ((1_000, 2_500),): GenderEstimate(gender=Gender.FEMALE, confidence=0.8),
        },
    )

    result, progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        speakers = repository.list_speakers(transcript_id)
        segments = repository.list_segments(transcript_id)
    assert len(speakers) == 2
    speakers_by_label = {speaker.label: speaker for speaker in speakers}
    assert speakers_by_label["SPEAKER_00"].estimated_gender == "male"
    assert speakers_by_label["SPEAKER_00"].confidence == pytest.approx(0.9)
    assert speakers_by_label["SPEAKER_01"].estimated_gender == "female"
    assert speakers_by_label["SPEAKER_01"].confidence == pytest.approx(0.8)
    segments_by_text = {segment.text: segment for segment in segments}
    assert segments_by_text["hello"].speaker_id == speakers_by_label["SPEAKER_00"].id
    assert segments_by_text["world"].speaker_id == speakers_by_label["SPEAKER_01"].id
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {"speaker_count": 2, "fallback": False}


def test_speaker_worker_rerun_replaces_speakers_without_integrity_error(
    tmp_path: Path,
) -> None:
    """A re-run nulls FKs, deletes stale speakers, then reassigns — no IntegrityError.

    The first run persists two speakers (SPEAKER_00, SPEAKER_01), each
    with a segment pointing at it — real, persisted rows exercising the
    ``ON DELETE RESTRICT`` foreign key. The second run's provider returns
    a single differently-labelled turn covering the whole span. If the
    worker (or the repository methods it calls) ever deleted the stale
    ``Speaker`` rows before nulling the segments that reference them,
    this second call would raise ``IntegrityError`` here — proving the
    ordering, not just asserting the end state.
    """
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(tmp_path)
    first_provider = FakeDiarizationProvider(
        turns=(
            DiarizationTurn(speaker_label="SPEAKER_00", start_ms=0, end_ms=1_000),
            DiarizationTurn(
                speaker_label="SPEAKER_01", start_ms=1_000, end_ms=2_500
            ),
        ),
    )
    first_result, _calls = _run_speaker_worker(first_provider, job_id)
    assert first_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        first_speakers = SqliteTranscriptRepository(session).list_speakers(
            transcript_id
        )
    assert len(first_speakers) == 2

    second_provider = FakeDiarizationProvider(
        turns=(
            DiarizationTurn(speaker_label="SPEAKER_X", start_ms=0, end_ms=2_500),
        ),
    )

    second_result, _calls = _run_speaker_worker(second_provider, job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        speakers = repository.list_speakers(transcript_id)
        segments = repository.list_segments(transcript_id)
    assert len(speakers) == 1
    assert speakers[0].label == "SPEAKER_X"
    assert {speaker.id for speaker in speakers}.isdisjoint(
        {speaker.id for speaker in first_speakers}
    )
    assert all(segment.speaker_id == speakers[0].id for segment in segments)


def test_speaker_worker_fallback_single_speaker_when_diarization_unavailable(
    tmp_path: Path,
) -> None:
    """A ``DiarizationUnavailableError`` falls back to one ``SPEAKER_00``."""
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(tmp_path)
    provider = FakeDiarizationProvider(
        detect_error=DiarizationUnavailableError("no huggingface token configured")
    )

    result, _progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        speakers = repository.list_speakers(transcript_id)
        segments = repository.list_segments(transcript_id)
    assert len(speakers) == 1
    assert speakers[0].label == "SPEAKER_00"
    assert all(segment.speaker_id == speakers[0].id for segment in segments)
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {"speaker_count": 1, "fallback": True}
    # The fallback range spans the transcript's full segment extent.
    assert provider.gender_calls == [((0, 2_500),)]


def test_speaker_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A silent video (no ``Transcript`` row) completes with no speakers."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.SPEAKER_DETECTION)
    provider = FakeDiarizationProvider()

    result, progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_speaker_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with no segments has nothing to diarize."""
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(
        tmp_path, segments=[]
    )
    provider = FakeDiarizationProvider()

    result, _progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        speakers = SqliteTranscriptRepository(session).list_speakers(transcript_id)
    assert speakers == []


def test_speaker_worker_skips_when_no_audio_asset(tmp_path: Path) -> None:
    """Segments exist but no ``audio`` asset row: defensive skip, not a failure."""
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(
        tmp_path, with_audio_asset=False
    )
    provider = FakeDiarizationProvider()

    result, _progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        speakers = SqliteTranscriptRepository(session).list_speakers(transcript_id)
    assert speakers == []


def test_speaker_worker_fails_when_audio_asset_file_missing(tmp_path: Path) -> None:
    """An ``audio`` asset row whose file vanished fails non-retryably."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.SPEAKER_DETECTION)
    _seed_audio_asset(video_id, tmp_path / "gone.wav")
    transcript_id = _seed_transcript(video_id, _DEFAULT_SPEAKER_SEGMENTS)
    provider = FakeDiarizationProvider()

    result, _progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
    with session_scope() as session:
        speakers = SqliteTranscriptRepository(session).list_speakers(transcript_id)
    assert speakers == []


def test_speaker_worker_gender_estimation_failure_degrades_that_speaker_only(
    tmp_path: Path,
) -> None:
    """One speaker's gender-estimation exception never fails the stage."""
    _video_id, job_id, transcript_id = _seed_speaker_detectable_video(tmp_path)
    turns = (
        DiarizationTurn(speaker_label="SPEAKER_00", start_ms=0, end_ms=1_000),
        DiarizationTurn(speaker_label="SPEAKER_01", start_ms=1_000, end_ms=2_500),
    )
    provider = FakeDiarizationProvider(
        turns=turns,
        gender_by_ranges={
            ((1_000, 2_500),): GenderEstimate(gender=Gender.FEMALE, confidence=0.8),
        },
        raise_gender_for=((0, 1_000),),
    )

    result, _progress_calls = _run_speaker_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        speakers = SqliteTranscriptRepository(session).list_speakers(transcript_id)
    speakers_by_label = {speaker.label: speaker for speaker in speakers}
    assert speakers_by_label["SPEAKER_00"].estimated_gender is None
    assert speakers_by_label["SPEAKER_00"].confidence is None
    assert speakers_by_label["SPEAKER_01"].estimated_gender == "female"


def test_speaker_worker_fails_when_job_record_missing() -> None:
    """A missing job record fails non-retryably (invariant violation)."""
    provider = FakeDiarizationProvider()

    result, _progress_calls = _run_speaker_worker(provider, uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


# -- TranslationWorker --------------------------------------------------------


class FakeTranslationProvider(TranslationProvider):
    """Returns canned ``translate_batch``/``refine_batch`` results or errors.

    ``refine_batch_calls`` (and, since ADR-0020 WP-2's phrase cache,
    ``translate_batch_calls``) count invocations so a test can assert a
    call was never attempted at all — e.g. refinement when translation
    itself fails (ADR-0014's ruling that refinement must not even be
    tried), or *either* call when every segment is a cache hit.
    ``*_call_args`` record each call's exact input tuple so a cache test
    can assert precisely which (and how many) texts still needed a live
    provider call. ``provider_id`` defaults to the historical hardcoded
    ``"fake-translation"`` id but is overridable so a test can force two
    provider instances to collide (same cache key) or stay distinct.
    """

    name = "Fake Translation"

    def __init__(
        self,
        batch_result: tuple[str, ...] | None = None,
        error: TranslationUnavailableError | None = None,
        refine_result: tuple[str, ...] | None = None,
        refine_error: TranslationUnavailableError | None = None,
        provider_id: str = "fake-translation",
    ) -> None:
        self.id = provider_id
        self._batch_result = batch_result
        self._error = error
        self._refine_result = refine_result
        self._refine_error = refine_error
        self.translate_batch_calls = 0
        self.refine_batch_calls = 0
        self.translate_batch_call_args: list[tuple[str, ...]] = []
        self.refine_batch_call_args: list[tuple[str, ...]] = []

    async def initialize(self) -> None:
        """No-op: the fake has nothing to prepare."""

    async def health_check(self) -> ProviderHealth:
        """Report a healthy fake engine."""
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="0.0",
            model="fake",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        """No-op: the fake holds no resources."""

    async def translate(self, text: str) -> str:
        """Unused by the worker (it only calls ``translate_batch``)."""
        raise NotImplementedError

    async def translate_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Return the canned batch result, or raise the canned error."""
        self.translate_batch_calls += 1
        self.translate_batch_call_args.append(tuple(texts))
        if self._error is not None:
            raise self._error
        assert self._batch_result is not None
        return self._batch_result

    async def refine(self, text: str) -> str:
        """Unused by the worker (it only calls ``refine_batch``)."""
        raise NotImplementedError

    async def refine_batch(self, texts: Sequence[str]) -> tuple[str, ...]:
        """Return the canned refine result, or raise the canned error."""
        self.refine_batch_calls += 1
        self.refine_batch_call_args.append(tuple(texts))
        if self._refine_error is not None:
            raise self._refine_error
        assert self._refine_result is not None
        return self._refine_result

    async def supported_languages(self) -> tuple[str, ...]:
        """Report the fixed Khmer-only claim (ADR-0013)."""
        return ("km",)


def _seed_translatable_video(
    tmp_path: Path,
    segments: list[tuple[int, int, str]] | None = None,
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + job + transcript+segments, return their ids."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.TRANSLATION)
    transcript_id = _seed_transcript(
        video_id,
        _DEFAULT_SPEAKER_SEGMENTS if segments is None else segments,
    )
    return video_id, job_id, transcript_id


def _run_translation_worker(
    provider: TranslationProvider, job_id: UUID
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.TRANSLATION,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(TranslationWorker(provider).run(context))
    return result, progress_calls


def test_translation_worker_persists_one_translation_per_segment(
    tmp_path: Path,
) -> None:
    """A successful run persists one ``Translation`` row per segment, in order.

    ``refine_result`` is supplied equal to ``batch_result`` here: this
    test's intent is the per-segment persistence mechanics (ordering,
    ``source_text``, ``provider``, ``reviewed``), not refinement itself
    (that gets its own dedicated tests below), so keeping the refined
    and unrefined values identical keeps these assertions unchanged from
    Phase 11.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    provider = FakeTranslationProvider(
        batch_result=("សួសតី", "ពិភពវាតេលាក"),
        refine_result=("សួសតី", "ពិភពវាតេលាក"),
    )

    result, progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        repository = SqliteTranscriptRepository(session)
        segments = repository.list_segments(transcript_id)
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert len(translations) == 2
    translations_by_segment = {
        translation.segment_id: translation for translation in translations
    }
    assert set(translations_by_segment) == {segment.id for segment in segments}
    hello_segment, world_segment = segments
    assert translations_by_segment[hello_segment.id].source_text == "hello"
    assert (
        translations_by_segment[hello_segment.id].translated_text
        == "សួសតី"
    )
    assert translations_by_segment[world_segment.id].source_text == "world"
    assert (
        translations_by_segment[world_segment.id].translated_text
        == "ពិភពវាតេលាក"
    )
    for translation in translations:
        assert translation.provider == "fake-translation"
        assert translation.reviewed is False
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    # Fresh per-test database: both passes miss the (empty) cache for
    # both segments (ADR-0020 WP-2: 2 translate misses + 2 refine misses).
    assert metadata == {
        "translated_count": 2,
        "refined": True,
        "cache_hits": 0,
        "cache_misses": 4,
    }


def test_translation_worker_persists_refined_text_not_raw_translation(
    tmp_path: Path,
) -> None:
    """When refinement succeeds, the *refined* text is what gets persisted.

    ``batch_result`` and ``refine_result`` are deliberately distinct so
    the test can tell which one actually landed in the database
    (ADR-0014: only the final, refined text is ever persisted).
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    provider = FakeTranslationProvider(
        batch_result=("raw-1", "raw-2"),
        refine_result=("refined-1", "refined-2"),
    )

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert {t.translated_text for t in translations} == {"refined-1", "refined-2"}
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {
        "translated_count": 2,
        "refined": True,
        "cache_hits": 0,
        "cache_misses": 4,
    }


def test_translation_worker_degrades_to_unrefined_when_refinement_fails(
    tmp_path: Path,
) -> None:
    """A refinement failure persists the unrefined translation, still COMPLETED.

    ADR-0014's graceful-degrade: unlike a translation failure, a
    refinement failure never fails the stage. The unrefined text
    (``batch_result``) is what should land in the database, not
    whatever ``refine_batch`` would have returned had it succeeded.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    provider = FakeTranslationProvider(
        batch_result=("raw-1", "raw-2"),
        refine_error=TranslationUnavailableError("ollama unreachable"),
    )

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert result.error_code is None
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert len(translations) == 2
    assert {t.translated_text for t in translations} == {"raw-1", "raw-2"}
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {
        "translated_count": 2,
        "refined": False,
        "cache_hits": 0,
        "cache_misses": 4,
    }


def test_translation_worker_rerun_replaces_prior_translations(
    tmp_path: Path,
) -> None:
    """A re-run deletes the prior translations; only the new set survives.

    ``second_provider`` uses a distinct ``provider_id`` from
    ``first_provider`` (both used to share the hardcoded
    ``"fake-translation"`` id before ADR-0020 WP-2's phrase cache) —
    otherwise the second run's identical segment texts would hit the
    cache the first run populated and this test would only be proving
    the cache works, not that a re-run genuinely replaces prior
    translations with a fresh provider's output.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    first_provider = FakeTranslationProvider(
        batch_result=("first-1", "first-2"),
        refine_result=("first-refined-1", "first-refined-2"),
    )
    second_provider = FakeTranslationProvider(
        batch_result=("second-1", "second-2"),
        refine_result=("second-refined-1", "second-refined-2"),
        provider_id="fake-translation-2",
    )

    first_result, _calls = _run_translation_worker(first_provider, job_id)
    assert first_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        first_translations = SqliteTranslationRepository(
            session
        ).list_for_transcript(transcript_id)
    assert {t.translated_text for t in first_translations} == {
        "first-refined-1",
        "first-refined-2",
    }

    second_result, _calls = _run_translation_worker(second_provider, job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert len(translations) == 2
    assert {t.translated_text for t in translations} == {
        "second-refined-1",
        "second-refined-2",
    }
    assert {t.id for t in translations}.isdisjoint(
        {t.id for t in first_translations}
    )


def test_translation_worker_provider_failure_is_a_real_stage_failure(
    tmp_path: Path,
) -> None:
    """A provider failure fails the stage; nothing partially persists (ADR-0013).

    Also asserts refinement is never attempted when translation itself
    fails (ADR-0014): ``refine_batch_calls`` staying at zero proves the
    worker never even reached the refinement call, not just that the
    end state happens to look right.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    provider = FakeTranslationProvider(
        error=TranslationUnavailableError("ollama unreachable")
    )

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    assert provider.refine_batch_calls == 0
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert translations == []


def test_translation_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A silent video (no ``Transcript`` row) completes with no translations."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.TRANSLATION)
    provider = FakeTranslationProvider(batch_result=())

    result, progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        transcripts = SqliteTranscriptRepository(session).list_for_video(video_id)
    assert transcripts == []


def test_translation_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with no segments has nothing to translate."""
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path, segments=[])
    provider = FakeTranslationProvider(batch_result=())

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert translations == []


def test_translation_worker_fails_when_job_record_missing() -> None:
    """A missing job record fails non-retryably (invariant violation)."""
    provider = FakeTranslationProvider(batch_result=())

    result, _progress_calls = _run_translation_worker(provider, uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


# -- TranslationWorker phrase cache (ADR-0020 WP-2) ---------------------------


def _seed_cache_payload(
    pass_name: str, provider_id: str, text: str, payload: str, *, expires_at: datetime
) -> None:
    """Directly seed one ``cache_entries`` row under the worker's own key.

    Uses ``_cache_key`` (imported straight from the worker module) so
    every test proves a real cache hit/miss against the worker's actual
    key derivation, not a hand-rolled approximation of it.
    """
    with session_scope() as session:
        SqliteCacheRepository(session).save(
            CacheEntry(
                cache_key=_cache_key(pass_name, provider_id, text),
                cache_type="translation",
                provider=provider_id,
                payload=payload,
                expires_at=expires_at,
            )
        )


def test_translation_worker_cache_hit_skips_provider_call(tmp_path: Path) -> None:
    """A fully cached run never calls ``translate_batch``/``refine_batch`` at all.

    ``provider`` is constructed with no canned results at all: if the
    worker mistakenly reached the provider, the fake's own
    ``assert self._batch_result is not None`` (or the refine
    equivalent) would fail the test just as loudly as the explicit call
    counters below do.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(
        tmp_path, segments=[(0, 1_000, "hello"), (1_000, 2_000, "world")]
    )
    provider = FakeTranslationProvider()
    future = datetime.now(UTC) + timedelta(days=1)
    for text, translated in (("hello", "cached-hello"), ("world", "cached-world")):
        _seed_cache_payload(
            "translate", provider.id, text, translated, expires_at=future
        )
    for translated, refined in (
        ("cached-hello", "cached-hello-refined"),
        ("cached-world", "cached-world-refined"),
    ):
        _seed_cache_payload(
            "refine", provider.id, translated, refined, expires_at=future
        )

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert provider.translate_batch_calls == 0
    assert provider.refine_batch_calls == 0
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert {t.translated_text for t in translations} == {
        "cached-hello-refined",
        "cached-world-refined",
    }
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {
        "translated_count": 2,
        "refined": True,
        "cache_hits": 4,
        "cache_misses": 0,
    }


def test_translation_worker_cache_miss_persists_for_next_run(tmp_path: Path) -> None:
    """A first run's cache miss is stored so an identical second run hits it.

    ``second_provider`` shares ``first_provider``'s default provider id
    but supplies no canned batch/refine results — the second run only
    succeeds at all if it is served entirely from the cache the first
    run wrote.
    """
    _video_id, job_id, transcript_id = _seed_translatable_video(tmp_path)
    first_provider = FakeTranslationProvider(
        batch_result=("raw-1", "raw-2"),
        refine_result=("refined-1", "refined-2"),
    )

    first_result, _calls = _run_translation_worker(first_provider, job_id)
    assert first_result.outcome is StageOutcome.COMPLETED
    assert first_provider.translate_batch_calls == 1
    assert first_provider.refine_batch_calls == 1

    second_provider = FakeTranslationProvider()
    second_result, _calls = _run_translation_worker(second_provider, job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    assert second_provider.translate_batch_calls == 0
    assert second_provider.refine_batch_calls == 0
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert {t.translated_text for t in translations} == {"refined-1", "refined-2"}
    assert second_result.metadata_json is not None
    metadata = json.loads(second_result.metadata_json)
    assert metadata == {
        "translated_count": 2,
        "refined": True,
        "cache_hits": 4,
        "cache_misses": 0,
    }


def test_translation_worker_expired_cache_entry_is_a_miss(tmp_path: Path) -> None:
    """An expired cache entry is not served; the provider is still called."""
    _video_id, job_id, transcript_id = _seed_translatable_video(
        tmp_path, segments=[(0, 1_000, "hello"), (1_000, 2_000, "world")]
    )
    provider = FakeTranslationProvider(
        batch_result=("fresh-1", "fresh-2"),
        refine_result=("fresh-refined-1", "fresh-refined-2"),
    )
    expired = datetime.now(UTC) - timedelta(days=1)
    for text in ("hello", "world"):
        _seed_cache_payload(
            "translate", provider.id, text, "stale-value", expires_at=expired
        )

    result, _progress_calls = _run_translation_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert provider.translate_batch_calls == 1
    assert provider.translate_batch_call_args == [("hello", "world")]
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert {t.translated_text for t in translations} == {
        "fresh-refined-1",
        "fresh-refined-2",
    }
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata["cache_misses"] == 4
    assert metadata["cache_hits"] == 0


def test_translation_worker_changed_source_text_is_a_cache_miss(
    tmp_path: Path,
) -> None:
    """Editing one segment's source text changes its checksum: a fresh miss.

    Runs two separate jobs against providers sharing the same default
    provider id: the first job caches "hello"/"world"; the second job's
    transcript keeps "world" unchanged but replaces the other segment's
    text with "hi there" — proving the cache miss is scoped to just the
    one edited segment (per-segment caching, TASKS.md WP-2), not the
    whole batch, since "world" still hits.
    """
    _video_id, first_job_id, _first_transcript_id = _seed_translatable_video(
        tmp_path, segments=[(0, 1_000, "hello"), (1_000, 2_000, "world")]
    )
    first_provider = FakeTranslationProvider(
        batch_result=("raw-hello", "raw-world"),
        refine_result=("refined-hello", "refined-world"),
    )
    first_result, _calls = _run_translation_worker(first_provider, first_job_id)
    assert first_result.outcome is StageOutcome.COMPLETED

    source = tmp_path / "clip2.mp4"
    source.write_bytes(b"irrelevant")
    second_video_id = _seed_video(source, audio_codec="aac")
    second_job_id = _seed_job(second_video_id, stage=Stage.TRANSLATION)
    second_transcript_id = _seed_transcript(
        second_video_id, [(0, 1_000, "hi there"), (1_000, 2_000, "world")]
    )
    second_provider = FakeTranslationProvider(
        batch_result=("raw-hi-there",),
        refine_result=("refined-hi-there",),
    )

    second_result, _calls = _run_translation_worker(second_provider, second_job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    assert second_provider.translate_batch_calls == 1
    assert second_provider.translate_batch_call_args == [("hi there",)]
    assert second_provider.refine_batch_calls == 1
    assert second_provider.refine_batch_call_args == [("raw-hi-there",)]
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            second_transcript_id
        )
    assert {t.translated_text for t in translations} == {
        "refined-hi-there",
        "refined-world",
    }
    assert second_result.metadata_json is not None
    metadata = json.loads(second_result.metadata_json)
    assert metadata["cache_hits"] == 2  # translate("world") + refine("raw-world")
    assert metadata["cache_misses"] == 2  # translate + refine of "hi there"


# -- TtsWorker ----------------------------------------------------------------


class FakeTtsProvider(TTSProvider):
    """Returns a canned ``SynthesizedAudio`` per input text, or a canned error.

    ``synthesize_calls`` records every text passed to ``synthesize``, in
    order, so a test can assert the worker stopped calling the provider
    after a mid-batch failure (proving it did not keep going past the
    failing translation).
    """

    id = "fake-tts"
    name = "Fake TTS"

    def __init__(
        self,
        audio_by_text: dict[str, SynthesizedAudio] | None = None,
        error_on_text: str | None = None,
        error: TtsUnavailableError | None = None,
    ) -> None:
        self._audio_by_text = audio_by_text or {}
        self._error_on_text = error_on_text
        self._error = error or TtsUnavailableError("mms unavailable")
        self.synthesize_calls: list[str] = []

    async def initialize(self) -> None:
        """No-op: the fake has nothing to prepare."""

    async def health_check(self) -> ProviderHealth:
        """Report a healthy fake engine."""
        return ProviderHealth(
            status=ProviderStatus.OK,
            version="0.0",
            model="fake",
            model_loaded=True,
        )

    async def shutdown(self) -> None:
        """No-op: the fake holds no resources."""

    async def synthesize(self, text: str) -> SynthesizedAudio:
        """Return the canned audio for ``text``, or raise the canned error."""
        self.synthesize_calls.append(text)
        if text == self._error_on_text:
            raise self._error
        return self._audio_by_text[text]


def _seed_tts_video(
    tmp_path: Path,
    segments: list[tuple[int, int, str]] | None = None,
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + job + transcript+segments for the TTS stage."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.TTS)
    transcript_id = _seed_transcript(
        video_id, _DEFAULT_SPEAKER_SEGMENTS if segments is None else segments
    )
    return video_id, job_id, transcript_id


def _seed_translations_for_transcript(
    transcript_id: UUID, translated_texts: Sequence[str]
) -> list[Translation]:
    """Persist one ``Translation`` row per transcript segment, in order.

    Mirrors what a real ``translation`` stage run would have already
    persisted before the ``tts`` stage runs.
    """
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
        repository = SqliteTranslationRepository(session)
        return [
            repository.save(
                Translation(
                    transcript_id=transcript_id,
                    segment_id=segment.id,
                    source_text=segment.text,
                    translated_text=text,
                    provider="fake-translation",
                )
            )
            for segment, text in zip(segments, translated_texts, strict=True)
        ]


def _run_tts_worker(
    provider: TTSProvider, job_id: UUID
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.TTS,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(TtsWorker(provider).run(context))
    return result, progress_calls


def _list_tts_outputs_for_translations(
    translations: list[Translation],
) -> list[TtsOutput]:
    """Return every ``TtsOutput`` row belonging to any of ``translations``."""
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        outputs: list[TtsOutput] = []
        for translation in translations:
            outputs.extend(repository.list_tts_outputs(translation.id))
        return outputs


def test_tts_worker_persists_one_tts_output_per_translation(
    tmp_path: Path, database: Settings
) -> None:
    """A successful run writes a WAV per translation and persists its metadata."""
    video_id, job_id, transcript_id = _seed_tts_video(tmp_path)
    translations = _seed_translations_for_transcript(
        transcript_id, ("សួសតី", "ពិភពវាតេលាក")
    )
    audio_by_text = {
        "សួសតី": SynthesizedAudio(samples=tuple(range(100, 116)), sample_rate=16000),
        "ពិភពវាតេលាក": SynthesizedAudio(
            samples=tuple(range(200, 232)), sample_rate=16000
        ),
    }
    provider = FakeTtsProvider(audio_by_text=audio_by_text)

    result, progress_calls = _run_tts_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    outputs = _list_tts_outputs_for_translations(translations)
    assert len(outputs) == 2
    outputs_by_translation = {output.translation_id: output for output in outputs}
    for translation in translations:
        output = outputs_by_translation[translation.id]
        expected_audio = audio_by_text[translation.translated_text]
        audio_path = Path(output.audio_path)
        assert audio_path == (
            database.data_directory
            / "media"
            / str(video_id)
            / "tts"
            / f"{translation.segment_id}.wav"
        )
        assert audio_path.is_file()
        assert output.checksum == compute_sha256(audio_path)
        expected_duration_ms = round(
            len(expected_audio.samples) / expected_audio.sample_rate * 1000
        )
        assert output.duration_ms == expected_duration_ms
        with wave.open(str(audio_path), "rb") as wav_file:
            assert wav_file.getnframes() == len(expected_audio.samples)
            assert wav_file.getframerate() == expected_audio.sample_rate
            assert wav_file.getnchannels() == 1
            assert wav_file.getsampwidth() == 2
    assert result.provider == "fake-tts"
    assert result.metadata_json is not None
    metadata = json.loads(result.metadata_json)
    assert metadata == {"synthesized_count": 2}


def test_tts_worker_rerun_replaces_prior_tts_outputs_but_keeps_translations(
    tmp_path: Path,
) -> None:
    """A re-run replaces ``TtsOutput`` rows without touching ``Translation`` rows.

    Proves two things at once: the new narrow
    ``delete_tts_outputs_for_transcript`` method is what runs (not the
    existing, broader ``delete_for_transcript``), and that it correctly
    scopes its delete to only the transcript's own ``TtsOutput`` rows.
    """
    _video_id, job_id, transcript_id = _seed_tts_video(tmp_path)
    translations = _seed_translations_for_transcript(
        transcript_id, ("first-1", "first-2")
    )
    first_provider = FakeTtsProvider(
        audio_by_text={
            "first-1": SynthesizedAudio(samples=tuple(range(1, 17)), sample_rate=16000),
            "first-2": SynthesizedAudio(samples=tuple(range(1, 33)), sample_rate=16000),
        }
    )

    first_result, _calls = _run_tts_worker(first_provider, job_id)
    assert first_result.outcome is StageOutcome.COMPLETED
    first_outputs = _list_tts_outputs_for_translations(translations)
    assert len(first_outputs) == 2

    second_provider = FakeTtsProvider(
        audio_by_text={
            "first-1": SynthesizedAudio(
                samples=tuple(range(50, 82)), sample_rate=16000
            ),
            "first-2": SynthesizedAudio(
                samples=tuple(range(50, 66)), sample_rate=16000
            ),
        }
    )

    second_result, _calls = _run_tts_worker(second_provider, job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    second_outputs = _list_tts_outputs_for_translations(translations)
    assert len(second_outputs) == 2
    assert {output.id for output in second_outputs}.isdisjoint(
        {output.id for output in first_outputs}
    )
    assert {output.checksum for output in second_outputs}.isdisjoint(
        {output.checksum for output in first_outputs}
    )
    with session_scope() as session:
        surviving_translations = SqliteTranslationRepository(
            session
        ).list_for_transcript(transcript_id)
    assert {t.id for t in surviving_translations} == {t.id for t in translations}
    assert [t.translated_text for t in surviving_translations] == [
        t.translated_text for t in translations
    ]


def test_tts_worker_mid_batch_failure_persists_zero_tts_outputs(
    tmp_path: Path,
) -> None:
    """A mid-batch synthesis failure leaves zero ``TtsOutput`` rows, not one.

    The first translation's synthesis succeeds before the second one
    raises, proving the all-or-nothing persistence design: a partially
    successful batch must not leave the first segment's output behind.
    """
    video_id, job_id, transcript_id = _seed_tts_video(tmp_path)
    translations = _seed_translations_for_transcript(
        transcript_id, ("first-text", "second-text")
    )
    provider = FakeTtsProvider(
        audio_by_text={
            "first-text": SynthesizedAudio(samples=(1, 2, 3, 4), sample_rate=16000)
        },
        error_on_text="second-text",
        error=TtsUnavailableError("mms unavailable"),
    )

    result, _progress_calls = _run_tts_worker(provider, job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    assert provider.synthesize_calls == ["first-text", "second-text"]
    outputs = _list_tts_outputs_for_translations(translations)
    assert outputs == []
    media_dir = _tts_media_dir(tmp_path, video_id)
    assert not media_dir.exists() or list(media_dir.iterdir()) == []


def _tts_media_dir(tmp_path: Path, video_id: UUID) -> Path:
    """Return the per-video TTS media directory under the test's data dir."""
    return tmp_path / "data" / "media" / str(video_id) / "tts"


def test_tts_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A silent video (no ``Transcript`` row) completes with nothing synthesized."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.TTS)
    provider = FakeTtsProvider()

    result, progress_calls = _run_tts_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    assert provider.synthesize_calls == []


def test_tts_worker_skips_when_transcript_has_zero_segments(tmp_path: Path) -> None:
    """A transcript with no segments has nothing to synthesize."""
    _video_id, job_id, _transcript_id = _seed_tts_video(tmp_path, segments=[])
    provider = FakeTtsProvider()

    result, _progress_calls = _run_tts_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert provider.synthesize_calls == []


def test_tts_worker_skips_when_no_translations(tmp_path: Path) -> None:
    """A transcript whose segments have no translations yet has nothing to do."""
    _video_id, job_id, transcript_id = _seed_tts_video(tmp_path)
    provider = FakeTtsProvider()

    result, _progress_calls = _run_tts_worker(provider, job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert provider.synthesize_calls == []
    with session_scope() as session:
        translations = SqliteTranslationRepository(session).list_for_transcript(
            transcript_id
        )
    assert translations == []


def test_tts_worker_fails_when_job_record_missing() -> None:
    """A missing job record fails non-retryably (invariant violation)."""
    provider = FakeTtsProvider()

    result, _progress_calls = _run_tts_worker(provider, uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


# -- AudioAlignmentWorker -----------------------------------------------


def _seed_alignment_video(
    tmp_path: Path,
    segments: list[tuple[int, int, str]],
    *,
    video_duration_ms: int = 10_000,
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + job + transcript+segments for the alignment stage."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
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
                duration_ms=video_duration_ms,
                video_codec="h264",
                audio_codec="aac",
                checksum="abc123",
            )
        )
    job_id = _seed_job(video.id, stage=Stage.AUDIO_ALIGNMENT)
    transcript_id = _seed_transcript(video.id, segments)
    return video.id, job_id, transcript_id


def _seed_alignment_translation_and_tts_output(
    transcript_id: UUID,
    segment_id: UUID,
    tmp_path: Path,
    *,
    sample_count: int = 16_000,
    sample_rate: int = 16_000,
    label: str,
) -> tuple[Translation, TtsOutput]:
    """Persist one Translation + a real WAV file + its TtsOutput row.

    Mirrors what real translation/tts stage runs would already have
    persisted before the alignment stage runs — a real, readable WAV
    file (not a byte-string placeholder), since ``align_audio`` actually
    reads it.
    """
    with session_scope() as session:
        segment = next(
            s
            for s in SqliteTranscriptRepository(session).list_segments(
                transcript_id
            )
            if s.id == segment_id
        )
        translation = SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment_id,
                source_text=segment.text,
                translated_text=f"khmer-{label}",
                provider="fake-tts",
            )
        )
    wav_path = tmp_path / f"tts-{label}.wav"
    samples = array.array("h", [1000] * sample_count)
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    with session_scope() as session:
        tts_output = SqliteTranslationRepository(session).save_tts_output(
            TtsOutput(
                translation_id=translation.id,
                audio_path=str(wav_path),
                duration_ms=round(sample_count / sample_rate * 1000),
                checksum=compute_sha256(wav_path),
            )
        )
    return translation, tts_output


def _run_audio_alignment_worker(
    job_id: UUID,
) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.AUDIO_ALIGNMENT,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(AudioAlignmentWorker().run(context))
    return result, progress_calls


def test_audio_alignment_worker_refines_tts_output_in_place(
    tmp_path: Path,
) -> None:
    """A successful alignment overwrites the same TtsOutput row's audio/duration."""
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_100, "hello")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    translation, tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id,
        segments[0].id,
        tmp_path,
        sample_count=16_000,  # 1000ms source, target is 1100ms (segment span)
        label="a",
    )
    original_id = tts_output.id
    original_path = tts_output.audio_path

    result, progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    with session_scope() as session:
        outputs = SqliteTranslationRepository(session).list_tts_outputs(
            translation.id
        )
    assert len(outputs) == 1
    refined = outputs[0]
    assert refined.id == original_id  # same row, refined in place
    assert refined.audio_path != original_path  # new file under audio_alignment/
    assert Path(refined.audio_path).is_file()
    assert abs(refined.duration_ms - 1_100) <= 100
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 1}


def test_audio_alignment_worker_uses_next_segment_start_as_ceiling(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A segment's ceiling is the next segment's start_ms, not the video's end.

    Segment 1 spans 0-900ms with a 2000ms source WAV. Even at the max
    15% compression bound (floor ~1739ms — well beyond ffmpeg's rounding
    tolerance either side of that estimate), the aligned audio still
    overflows the 1000ms gap before segment 2 starts, but comfortably
    fits before the video's 10000ms end. The worker only logs an
    overflow warning when the aligned audio exceeds its *ceiling*; if it
    used the video's duration as that ceiling instead of the next
    segment's start_ms, no warning would fire. Asserting the warning
    DOES fire — via `caplog`, since `within_ceiling` isn't otherwise
    exposed outside the worker — proves the neighbor-based ceiling was
    actually used.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path,
        [(0, 900, "first"), (1_000, 2_000, "second")],
        video_duration_ms=10_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _translation, _tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=32_000, label="first"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert any(
        "overflows past its sync ceiling" in record.message
        for record in caplog.records
    )


def test_audio_alignment_worker_last_segment_uses_video_duration_as_ceiling(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The last (only) segment's ceiling falls back to the video's duration_ms.

    There is no next segment to supply a ceiling, so this segment's
    aligned audio must be checked against `video_duration_ms` instead.
    The source WAV is 2000ms against a 1000ms target — even at the max
    15% compression bound (floor ~1739ms), it deliberately overflows a
    video duration set to 1500ms. If the worker instead used no ceiling
    (or an unbounded one) for the last segment, no warning would fire;
    asserting it DOES fire proves `video_duration_ms` was actually used.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "only")], video_duration_ms=1_500
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    translation, _tts_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=32_000, label="only"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        outputs = SqliteTranslationRepository(session).list_tts_outputs(
            translation.id
        )
    assert len(outputs) == 1
    assert any(
        "overflows past its sync ceiling" in record.message
        for record in caplog.records
    )


def test_audio_alignment_worker_degrades_gracefully_on_one_segment_failure(
    tmp_path: Path,
) -> None:
    """One segment's alignment failure leaves its TtsOutput untouched, others proceed.

    Forces a failure by pointing one segment's TtsOutput.audio_path at a
    nonexistent file (align_audio raises AudioAlignmentError reading it)
    while a second, valid segment succeeds normally.
    """
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path,
        [(0, 1_000, "broken"), (2_000, 3_000, "ok")],
        video_duration_ms=10_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    broken_translation, broken_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[0].id, tmp_path, sample_count=16_000, label="broken"
    )
    ok_translation, _ok_output = _seed_alignment_translation_and_tts_output(
        transcript_id, segments[1].id, tmp_path, sample_count=16_000, label="ok"
    )
    # Corrupt the first segment's audio file after seeding so align_audio
    # fails reading it (wave.Error), while the DB row still points at it.
    Path(broken_output.audio_path).write_bytes(b"not-a-real-wav")

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED  # stage itself still completes
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        broken_outputs = repository.list_tts_outputs(broken_translation.id)
        ok_outputs = repository.list_tts_outputs(ok_translation.id)
    assert len(broken_outputs) == 1
    assert broken_outputs[0].id == broken_output.id
    assert broken_outputs[0].audio_path == broken_output.audio_path  # untouched
    assert len(ok_outputs) == 1
    assert Path(ok_outputs[0].audio_path).is_file()
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 1}  # only the "ok" segment counted


def test_audio_alignment_worker_skips_segment_with_no_translation(
    tmp_path: Path,
) -> None:
    """A segment with no Translation yet is skipped, not an error."""
    _video_id, job_id, _transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "untranslated")]
    )

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_segment_with_no_tts_output(
    tmp_path: Path,
) -> None:
    """A segment with a Translation but no TtsOutput yet is skipped, not an error."""
    _video_id, job_id, transcript_id = _seed_alignment_video(
        tmp_path, [(0, 1_000, "no-audio-yet")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
        SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segments[0].id,
                source_text="no-audio-yet",
                translated_text="khmer-text",
                provider="fake-translation",
            )
        )

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A video with no transcript at all completes with nothing aligned."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.AUDIO_ALIGNMENT)

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with zero segments completes with nothing aligned."""
    _video_id, job_id, _transcript_id = _seed_alignment_video(tmp_path, [])

    result, _progress_calls = _run_audio_alignment_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"aligned_count": 0}


def test_audio_alignment_worker_fails_when_job_record_missing() -> None:
    """A nonexistent job id fails with INVALID_MEDIA, not a crash."""
    result, _progress_calls = _run_audio_alignment_worker(uuid4())

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"


# -- RenderingWorker ----------------------------------------------------------

_RENDER_SILENCE_PEAK_CEILING = 100  # int16 amplitude regarded as silence
_RENDER_TONE_PEAK_FLOOR = 1000  # int16 amplitude regarded as audible tone


def _seed_rendering_video(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    segments: list[tuple[int, int, str]],
    *,
    real_duration_s: float = 1.0,
    row_duration_ms: int | None = None,
    width: int = 64,
    height: int = 48,
) -> tuple[UUID, UUID, UUID]:
    """Seed a REAL video file + job + transcript for the rendering stage.

    Unlike ``_seed_video``'s hardcoded 500 ms row, the ``Video`` row's
    ``duration_ms`` here matches the real rendered fixture (the worker
    validates its output against that row), unless ``row_duration_ms``
    deliberately diverges to force a validation failure.
    """
    source = make_sample_video(
        tmp_path / "clip.mp4",
        duration=real_duration_s,
        width=width,
        height=height,
    )
    duration_ms = (
        row_duration_ms
        if row_duration_ms is not None
        else int(real_duration_s * 1000)
    )
    with session_scope() as session:
        project = SqliteProjectRepository(session).save(
            Project(name="Demo", root_path="/projects/demo")
        )
        video = SqliteVideoRepository(session).save(
            Video(
                project_id=project.id,
                filename=source.name,
                source_path=str(source),
                width=width,
                height=height,
                fps=10.0,
                duration_ms=duration_ms,
                video_codec="h264",
                audio_codec="aac",
                checksum="abc123",
            )
        )
    job_id = _seed_job(video.id, stage=Stage.RENDERING)
    transcript_id = _seed_transcript(video.id, segments)
    return video.id, job_id, transcript_id


def _seed_rendering_tts_output(
    transcript_id: UUID,
    segment_id: UUID,
    tmp_path: Path,
    *,
    duration_ms: int,
    label: str,
) -> tuple[Translation, TtsOutput]:
    """Persist one Translation + a real sine-tone WAV + its TtsOutput row.

    A clearly audible 220 Hz tone (not the alignment tests' quiet
    constant) so tests can assert the tone's presence inside the
    rendered MP4's decoded audio — the non-tautological proof that a
    segment really made it into the mix.
    """
    sample_rate = 24_000
    sample_count = int(sample_rate * duration_ms / 1000)
    with session_scope() as session:
        segment = next(
            s
            for s in SqliteTranscriptRepository(session).list_segments(
                transcript_id
            )
            if s.id == segment_id
        )
        translation = SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment_id,
                source_text=segment.text,
                translated_text=f"khmer-{label}",
                provider="fake-translation",
            )
        )
    wav_path = tmp_path / f"dub-{label}.wav"
    samples = array.array(
        "h",
        (
            int(8000 * math.sin(2 * math.pi * 220 * index / sample_rate))
            for index in range(sample_count)
        ),
    )
    with wave.open(str(wav_path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(samples.tobytes())
    with session_scope() as session:
        tts_output = SqliteTranslationRepository(session).save_tts_output(
            TtsOutput(
                translation_id=translation.id,
                audio_path=str(wav_path),
                duration_ms=duration_ms,
                checksum=compute_sha256(wav_path),
            )
        )
    return translation, tts_output


def _run_rendering_worker(job_id: UUID) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.RENDERING,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(RenderingWorker().run(context))
    return result, progress_calls


def _list_render_jobs(job_id: UUID) -> list[RenderJob]:
    """Return the job's persisted render rows."""
    with session_scope() as session:
        return SqliteJobRepository(session).list_render_jobs(job_id)


def _rendering_media_dir(tmp_path: Path, video_id: UUID) -> Path:
    """Return the per-video rendering media directory under the test data dir."""
    return tmp_path / "data" / "media" / str(video_id) / "rendering"


def _decode_rendered_audio(
    mp4_path: Path, wav_path: Path
) -> tuple[array.array[int], int]:
    """Decode the rendered MP4's audio track to PCM samples (test-only)."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(mp4_path),
            "-vn",
            "-c:a",
            "pcm_s16le",
            str(wav_path),
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    with wave.open(str(wav_path), "rb") as wav_file:
        assert wav_file.getnchannels() == 1  # the dub track is mono
        sample_rate = wav_file.getframerate()
        raw = wav_file.readframes(wav_file.getnframes())
    samples: array.array[int] = array.array("h")
    samples.frombytes(raw)
    return samples, sample_rate


def _peak_between(
    samples: array.array[int], sample_rate: int, start_ms: int, end_ms: int
) -> int:
    """Return the absolute peak amplitude within a millisecond window."""
    window = samples[
        int(sample_rate * start_ms / 1000) : int(sample_rate * end_ms / 1000)
    ]
    if not window:
        return 0
    return max(max(window), -min(window))


def _force_libx264(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the worker's detected encoder to libx264 for determinism.

    The suite's tiny 64x48 fixtures are below NVENC's minimum frame
    size, so on a GPU machine the real detection would pick
    ``h264_nvenc`` and every render would exercise the in-worker
    fallback instead of the path under test.
    """
    monkeypatch.setattr(
        "backend.app.workers.rendering_worker.detect_video_encoder",
        lambda: "libx264",
    )


def test_rendering_worker_renders_mp4_and_persists_one_render_job_row(
    tmp_path: Path,
    database: Settings,
    make_sample_video: Callable[..., Path],
) -> None:
    """The success path: a real, ffprobe-valid MP4 plus one completed row.

    Uses a 256x144 source (valid for both encoders — above NVENC's
    minimum frame size) and whatever encoder the real detection picks,
    asserting the row records exactly that pick.
    """
    video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path,
        make_sample_video,
        [(0, 800, "hello")],
        real_duration_s=1.0,
        width=256,
        height=144,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )

    result, progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    assert progress_calls == sorted(progress_calls)
    # coarse milestones: mix complete, encode complete, validated
    assert {0.4, 0.8, 0.9}.issubset(set(progress_calls))

    rendering_dir = _rendering_media_dir(tmp_path, video_id)
    output_path = rendering_dir / f"{job_id}.mp4"
    assert output_path.is_file()
    probed = probe_media(output_path)
    assert probed.video_codec == "h264"
    assert probed.audio_codec == "aac"
    assert abs(probed.duration_ms - 1000) <= 1000

    rows = _list_render_jobs(job_id)
    assert len(rows) == 1
    row = rows[0]
    assert row.completed is True
    assert row.encoder == detect_video_encoder()  # the actual cached pick
    assert row.preset == "standard"
    assert row.output_path == str(output_path)
    assert row.render_duration_ms is not None
    assert row.render_duration_ms > 0
    assert str(database.data_directory) in row.output_path

    # temp/intermediate files are removed on success (rendering spec)
    assert not list(rendering_dir.glob("*.dub.wav"))
    assert not list(rendering_dir.glob("*.filter_complex"))

    metadata = json.loads(result.metadata_json or "{}")
    assert metadata["mixed_segment_count"] == 1
    assert metadata["omitted_segment_count"] == 0
    assert metadata["encoder"] == row.encoder


def test_rendering_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A video with no transcript completes as a logged no-op, nothing persisted."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.RENDERING)

    result, progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    assert _list_render_jobs(job_id) == []
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"mixed_segment_count": 0}


def test_rendering_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with zero segments completes with nothing rendered."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.RENDERING)
    _seed_transcript(video_id, [])

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert _list_render_jobs(job_id) == []
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"mixed_segment_count": 0}


def test_rendering_worker_skips_when_no_segment_has_tts_output(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Zero segments with a TtsOutput is a skip, not per-segment warnings.

    One segment has a Translation but no TtsOutput, the other nothing at
    all — the stage completes as a no-op and the per-segment omission
    warning must NOT fire (it is reserved for a segment missing audio
    while others have it).
    """
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.RENDERING)
    transcript_id = _seed_transcript(
        video_id, [(0, 400, "translated"), (400, 500, "bare")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
        SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segments[0].id,
                source_text="translated",
                translated_text="khmer-translated",
                provider="fake-translation",
            )
        )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert _list_render_jobs(job_id) == []
    assert not any(
        "omitting segment" in record.getMessage() for record in caplog.records
    )
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"mixed_segment_count": 0}


def test_rendering_worker_omits_tts_less_segment_and_renders_the_rest(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A segment without a TtsOutput is warned about and omitted, not fatal.

    Non-tautological beyond the log line: the rendered MP4's decoded
    audio is genuinely audible inside the covered segment's window and
    genuinely silent inside the omitted segment's window — proving the
    mix really contained exactly the one available segment.
    """
    _force_libx264(monkeypatch)
    video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path,
        make_sample_video,
        [(500, 1_300, "voiced"), (2_000, 2_800, "unvoiced")],
        real_duration_s=3.0,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=800, label="voiced"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert any(
        "omitting segment" in record.getMessage()
        and str(segments[1].id) in record.getMessage()
        for record in caplog.records
    )

    rows = _list_render_jobs(job_id)
    assert len(rows) == 1
    samples, sample_rate = _decode_rendered_audio(
        Path(rows[0].output_path), tmp_path / "decoded.wav"
    )
    assert (
        _peak_between(samples, sample_rate, 600, 1_200) > _RENDER_TONE_PEAK_FLOOR
    )
    assert (
        _peak_between(samples, sample_rate, 0, 400) < _RENDER_SILENCE_PEAK_CEILING
    )
    assert (
        _peak_between(samples, sample_rate, 2_000, 2_900)
        < _RENDER_SILENCE_PEAK_CEILING
    )
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata["mixed_segment_count"] == 1
    assert metadata["omitted_segment_count"] == 1


def test_rendering_worker_rerun_replaces_prior_render_job_row(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A re-run leaves exactly ONE row (old rows deleted), output path reused."""
    _force_libx264(monkeypatch)
    _video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path, make_sample_video, [(0, 800, "hello")], real_duration_s=1.0
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )

    first_result, _calls = _run_rendering_worker(job_id)
    assert first_result.outcome is StageOutcome.COMPLETED
    first_rows = _list_render_jobs(job_id)
    assert len(first_rows) == 1

    second_result, _calls = _run_rendering_worker(job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    second_rows = _list_render_jobs(job_id)
    assert len(second_rows) == 1
    assert second_rows[0].id != first_rows[0].id
    assert second_rows[0].output_path == first_rows[0].output_path
    assert Path(second_rows[0].output_path).is_file()


def test_rendering_worker_rerun_never_touches_tts_outputs_or_translations(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render runs/re-runs replace only render rows (Phase 13 precedent).

    ``Translation`` and ``TtsOutput`` rows must survive two full render
    runs byte-for-byte: same ids, same text, same audio paths, same
    checksums.
    """
    _force_libx264(monkeypatch)
    _video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path, make_sample_video, [(0, 800, "hello")], real_duration_s=1.0
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    translation, tts_output = _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )

    first_result, _calls = _run_rendering_worker(job_id)
    second_result, _calls = _run_rendering_worker(job_id)

    assert first_result.outcome is StageOutcome.COMPLETED
    assert second_result.outcome is StageOutcome.COMPLETED
    with session_scope() as session:
        repository = SqliteTranslationRepository(session)
        surviving_translations = repository.list_for_transcript(transcript_id)
        surviving_outputs = repository.list_tts_outputs(translation.id)
    assert [t.id for t in surviving_translations] == [translation.id]
    assert surviving_translations[0].translated_text == translation.translated_text
    assert [o.id for o in surviving_outputs] == [tts_output.id]
    assert surviving_outputs[0].audio_path == tts_output.audio_path
    assert surviving_outputs[0].checksum == tts_output.checksum
    assert Path(tts_output.audio_path).is_file()


def test_rendering_worker_validation_failure_persists_nothing_and_preserves_temp(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """All-or-nothing: an out-of-tolerance output persists NO row.

    The Video row claims 1000 ms but the real file lasts 3000 ms, so the
    encoded output's duration lands ~2000 ms outside ADR-0016's ±1000 ms
    tolerance — a genuine end-to-end validation failure, no mocks. The
    intermediate dub WAV must be preserved for diagnostics.
    """
    _force_libx264(monkeypatch)
    video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path,
        make_sample_video,
        [(0, 800, "hello")],
        real_duration_s=3.0,
        row_duration_ms=1_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "RENDER_FAILED"
    assert result.error_message == "output duration outside tolerance"
    assert _list_render_jobs(job_id) == []
    # the intermediate dub WAV is preserved on failure (rendering spec)
    rendering_dir = _rendering_media_dir(tmp_path, video_id)
    assert (rendering_dir / f"{job_id}.dub.wav").is_file()


def test_rendering_worker_falls_back_to_libx264_when_nvenc_encode_fails(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An nvenc encode failure retries once on libx264 and records libx264.

    The detection is pinned to ``h264_nvenc`` and the nvenc encode
    forced to raise — the ADR-0016 in-worker degrade must complete the
    stage on the CPU encoder and persist the encoder ACTUALLY used.
    """
    monkeypatch.setattr(
        "backend.app.workers.rendering_worker.detect_video_encoder",
        lambda: "h264_nvenc",
    )
    encode_attempts: list[str] = []

    def flaky_render_video(
        source_path: Path,
        dub_audio_path: Path,
        output_path: Path,
        *,
        encoder: str,
        source_duration_ms: int,
        preset: str,
    ) -> None:
        encode_attempts.append(encoder)
        if encoder == "h264_nvenc":
            raise VideoRenderError("nvenc encode exited with a non-zero status")
        render_video(
            source_path,
            dub_audio_path,
            output_path,
            encoder=encoder,
            source_duration_ms=source_duration_ms,
            preset=preset,
        )

    monkeypatch.setattr(
        "backend.app.workers.rendering_worker.render_video", flaky_render_video
    )
    _video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path, make_sample_video, [(0, 800, "hello")], real_duration_s=1.0
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert encode_attempts == ["h264_nvenc", "libx264"]
    assert any(
        "retrying once with libx264" in record.getMessage()
        for record in caplog.records
    )
    rows = _list_render_jobs(job_id)
    assert len(rows) == 1
    assert rows[0].encoder == "libx264"
    assert rows[0].completed is True
    assert probe_media(Path(rows[0].output_path)).video_codec == "h264"
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata["encoder"] == "libx264"


def test_rendering_worker_fails_when_source_video_file_missing(
    tmp_path: Path,
) -> None:
    """A missing source video fails with SOURCE_FILE_MISSING, nothing persisted."""
    source = tmp_path / "missing.mp4"  # never created
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.RENDERING)
    transcript_id = _seed_transcript(video_id, [(0, 400, "hello")])
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=300, label="hello"
    )

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "SOURCE_FILE_MISSING"
    assert _list_render_jobs(job_id) == []


def test_rendering_worker_fails_when_job_record_missing() -> None:
    """A nonexistent job id fails with INVALID_MEDIA, not a crash."""
    missing_job_id = uuid4()

    result, _progress_calls = _run_rendering_worker(missing_job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
    assert _list_render_jobs(missing_job_id) == []


# -- RenderingWorker + cleanup_derived_media (Phase 17 WP-2, ADR-0017) -------


def _plant_derived_media_orphans(
    tmp_path: Path, video_id: UUID, *, tts_name: str
) -> list[Path]:
    """Plant prior-run orphans under the video's media dir before a render."""
    media_dir = tmp_path / "data" / "media" / str(video_id)
    (media_dir / "tts").mkdir(parents=True, exist_ok=True)
    (media_dir / "rendering").mkdir(parents=True, exist_ok=True)
    orphans = [
        media_dir / "tts" / tts_name,
        media_dir / "rendering" / f"{uuid4()}.dub.wav",
        media_dir / "rendering" / f"{uuid4()}.filter_complex",
    ]
    for orphan in orphans:
        orphan.write_bytes(b"orphan-bytes")
    return orphans


def test_rendering_worker_success_sweeps_superseded_derived_media(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The success path invokes cleanup_derived_media after persistence.

    A superseded ``tts/`` WAV (named for the real segment, as the tts
    stage would have) plus a prior run's rendering diagnostics all
    disappear after a successful render, while every live-referenced
    file — the current TtsOutput WAV and the just-persisted MP4 —
    survives.
    """
    _force_libx264(monkeypatch)
    video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path, make_sample_video, [(0, 800, "hello")], real_duration_s=1.0
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _translation, tts_output = _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )
    orphans = _plant_derived_media_orphans(
        tmp_path, video_id, tts_name=f"{segments[0].id}.wav"
    )

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    for orphan in orphans:
        assert not orphan.exists(), f"orphan {orphan.name} survived a success run"
    # live-referenced files survive the sweep
    assert Path(tts_output.audio_path).is_file()
    rows = _list_render_jobs(job_id)
    assert len(rows) == 1
    assert Path(rows[0].output_path).is_file()


def test_rendering_worker_failure_path_never_sweeps_derived_media(
    tmp_path: Path,
    make_sample_video: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A FAILED render must not clean: prior-run orphans all survive.

    Reuses the genuine validation-failure scenario (Video row claims
    1000 ms, real file lasts 3000 ms) — cleanup is a success-path-only
    invocation (ADR-0017), and a failed run's own diagnostics must stay
    (ADR-0016).
    """
    _force_libx264(monkeypatch)
    video_id, job_id, transcript_id = _seed_rendering_video(
        tmp_path,
        make_sample_video,
        [(0, 800, "hello")],
        real_duration_s=3.0,
        row_duration_ms=1_000,
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_rendering_tts_output(
        transcript_id, segments[0].id, tmp_path, duration_ms=700, label="hello"
    )
    orphans = _plant_derived_media_orphans(
        tmp_path, video_id, tts_name=f"{segments[0].id}.wav"
    )

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.FAILED
    for orphan in orphans:
        assert orphan.is_file(), f"orphan {orphan.name} was swept on a FAILED run"
    # this run's own dub WAV diagnostics are also preserved (ADR-0016)
    rendering_dir = _rendering_media_dir(tmp_path, video_id)
    assert (rendering_dir / f"{job_id}.dub.wav").is_file()


def test_rendering_worker_skip_path_never_sweeps_derived_media(
    tmp_path: Path,
) -> None:
    """A skipped (no-transcript) run must not clean: orphans all survive."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.RENDERING)
    orphans = _plant_derived_media_orphans(
        tmp_path, video_id, tts_name="superseded.wav"
    )

    result, _progress_calls = _run_rendering_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED  # the skip no-op
    assert _list_render_jobs(job_id) == []
    for orphan in orphans:
        assert orphan.is_file(), f"orphan {orphan.name} was swept on a skip run"


# -- ExportWorker (Phase 18 WP-1, ADR-0018) -----------------------------------

_KHMER_HELLO = "ជំរាបសួរ"  # "hello"
_KHMER_WORLD = "ពិភពលោក"  # "world"

_SUBTITLE_FILENAMES = frozenset(
    {
        "original.srt",
        "original.vtt",
        "khmer.srt",
        "khmer.vtt",
        "bilingual.srt",
        "bilingual.vtt",
    }
)

_DEFAULT_EXPORT_SEGMENTS: list[tuple[int, int, str]] = [
    (0, 1_000, "hello"),
    (1_000, 2_500, "world"),
]


def _seed_export_video(
    tmp_path: Path, segments: list[tuple[int, int, str]]
) -> tuple[UUID, UUID, UUID]:
    """Seed a video + export-stage job + transcript, returning their ids."""
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec="aac")
    job_id = _seed_job(video_id, stage=Stage.EXPORT)
    transcript_id = _seed_transcript(video_id, segments)
    return video_id, job_id, transcript_id


def _seed_export_translation(
    transcript_id: UUID, segment_id: UUID, source_text: str, translated_text: str
) -> None:
    """Persist one Translation row (real Khmer text) for a segment."""
    with session_scope() as session:
        SqliteTranslationRepository(session).save(
            Translation(
                transcript_id=transcript_id,
                segment_id=segment_id,
                source_text=source_text,
                translated_text=translated_text,
                provider="fake-translation",
            )
        )


def _seed_fully_translated_export_video(
    tmp_path: Path,
) -> tuple[UUID, UUID, UUID]:
    """Seed the default two-segment export fixture with both segments translated."""
    video_id, job_id, transcript_id = _seed_export_video(
        tmp_path, _DEFAULT_EXPORT_SEGMENTS
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_export_translation(transcript_id, segments[0].id, "hello", _KHMER_HELLO)
    _seed_export_translation(transcript_id, segments[1].id, "world", _KHMER_WORLD)
    return video_id, job_id, transcript_id


def _run_export_worker(job_id: UUID) -> tuple[StageResult, list[float]]:
    """Run the worker recording every progress call."""
    progress_calls: list[float] = []
    context = StageContext(
        job_id=job_id,
        stage=Stage.EXPORT,
        attempt=1,
        report_progress=progress_calls.append,
        is_cancelled=lambda: False,
    )
    result = asyncio.run(ExportWorker().run(context))
    return result, progress_calls


def _list_subtitle_assets(video_id: UUID) -> list[Asset]:
    """Return the video's persisted ``subtitle`` asset rows."""
    with session_scope() as session:
        return [
            asset
            for asset in SqliteVideoRepository(session).list_assets(video_id)
            if asset.asset_type == "subtitle"
        ]


def _export_media_dir(tmp_path: Path, video_id: UUID) -> Path:
    """Return the per-video export media directory under the test data dir."""
    return tmp_path / "data" / "media" / str(video_id) / "export"


def test_export_worker_writes_six_subtitle_files_and_asset_rows(
    tmp_path: Path, database: Settings
) -> None:
    """The success path: six files, six subtitle Asset rows, real Khmer text.

    Non-tautological on content: every assertion reads the files back
    from disk — mode-correct text (Khmer never leaks into ``original``,
    the original text never leaks into ``khmer``), format-correct
    timestamps (SRT comma / VTT period), the ``WEBVTT`` header, bilingual
    two-line cues, and no UTF-8 BOM in the leading bytes.
    """
    video_id, job_id, _transcript_id = _seed_fully_translated_export_video(tmp_path)

    result, progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[0] == 0.0
    assert progress_calls[-1] == 1.0
    assert progress_calls == sorted(progress_calls)
    # coarse milestones: files written, validated
    assert {0.6, 0.8}.issubset(set(progress_calls))

    export_dir = _export_media_dir(tmp_path, video_id)
    assert {path.name for path in export_dir.iterdir()} == set(_SUBTITLE_FILENAMES)

    original_srt = (export_dir / "original.srt").read_text(encoding="utf-8")
    khmer_srt = (export_dir / "khmer.srt").read_text(encoding="utf-8")
    bilingual_srt = (export_dir / "bilingual.srt").read_text(encoding="utf-8")
    khmer_vtt = (export_dir / "khmer.vtt").read_text(encoding="utf-8")

    assert "hello" in original_srt
    assert "world" in original_srt
    assert _KHMER_HELLO not in original_srt
    assert _KHMER_HELLO in khmer_srt
    assert _KHMER_WORLD in khmer_srt
    assert "hello" not in khmer_srt
    assert f"hello\n{_KHMER_HELLO}" in bilingual_srt  # two-line bilingual cue
    assert "00:00:01,000 --> 00:00:02,500" in khmer_srt  # SRT comma
    assert khmer_vtt.startswith("WEBVTT\n")
    assert "00:00:01.000 --> 00:00:02.500" in khmer_vtt  # VTT period
    assert _KHMER_HELLO in khmer_vtt
    # UTF-8 without BOM (ADR-0018 Risks), asserted on the raw bytes
    for name in _SUBTITLE_FILENAMES:
        assert not (export_dir / name).read_bytes().startswith(b"\xef\xbb\xbf")

    assets = _list_subtitle_assets(video_id)
    assert len(assets) == 6
    assert {Path(asset.file_path).name for asset in assets} == set(
        _SUBTITLE_FILENAMES
    )
    for asset in assets:
        assert asset.asset_type == "subtitle"
        assert Path(asset.file_path).is_file()
        assert str(database.data_directory) in asset.file_path

    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {
        "subtitle_file_count": 6,
        "cue_count": 2,
        "untranslated_segment_count": 0,
    }


def test_export_worker_rerun_replaces_prior_subtitle_assets(
    tmp_path: Path,
) -> None:
    """Replacement posture: a re-run leaves exactly six rows, stale files gone.

    A pre-existing subtitle Asset row (a legacy filename the new set does
    not reuse) is deleted along with its file on the first run; the
    second run replaces the first run's six rows with six fresh ones
    pointing at the same canonical paths.
    """
    video_id, job_id, _transcript_id = _seed_fully_translated_export_video(tmp_path)
    export_dir = _export_media_dir(tmp_path, video_id)
    export_dir.mkdir(parents=True, exist_ok=True)
    legacy_file = export_dir / "legacy.srt"
    legacy_file.write_text("stale", encoding="utf-8")
    with session_scope() as session:
        SqliteVideoRepository(session).save_asset(
            Asset(
                video_id=video_id,
                asset_type="subtitle",
                file_path=str(legacy_file),
            )
        )

    first_result, _calls = _run_export_worker(job_id)

    assert first_result.outcome is StageOutcome.COMPLETED
    first_assets = _list_subtitle_assets(video_id)
    assert len(first_assets) == 6
    assert not legacy_file.exists()  # stale row's file removed best-effort
    assert all(
        Path(asset.file_path).name != "legacy.srt" for asset in first_assets
    )

    second_result, _calls = _run_export_worker(job_id)

    assert second_result.outcome is StageOutcome.COMPLETED
    second_assets = _list_subtitle_assets(video_id)
    assert len(second_assets) == 6
    assert {asset.id for asset in second_assets}.isdisjoint(
        {asset.id for asset in first_assets}
    )
    assert {asset.file_path for asset in second_assets} == {
        asset.file_path for asset in first_assets
    }
    for asset in second_assets:
        assert Path(asset.file_path).is_file()


def test_export_worker_untranslated_segment_degrades_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A translation-less segment keeps its original text in khmer/bilingual.

    Non-tautological beyond the log lines: the khmer-mode FILE genuinely
    contains the untranslated segment's original text (and the translated
    segment's Khmer), and exactly ONE warning fires per affected mode run
    (khmer + bilingual = two, never one for the original mode).
    """
    video_id, job_id, transcript_id = _seed_export_video(
        tmp_path, _DEFAULT_EXPORT_SEGMENTS
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_export_translation(transcript_id, segments[0].id, "hello", _KHMER_HELLO)
    # segments[1] ("world") deliberately left untranslated

    with caplog.at_level(logging.WARNING):
        result, _progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    export_dir = _export_media_dir(tmp_path, video_id)
    khmer_srt = (export_dir / "khmer.srt").read_text(encoding="utf-8")
    bilingual_srt = (export_dir / "bilingual.srt").read_text(encoding="utf-8")
    assert _KHMER_HELLO in khmer_srt
    assert "world" in khmer_srt  # the degrade: original text stands in
    assert _KHMER_WORLD not in khmer_srt
    # the degraded bilingual cue is the single original line, not doubled
    assert "00:00:01,000 --> 00:00:02,500\nworld\n" in bilingual_srt
    assert "world\nworld" not in bilingual_srt

    degrade_warnings = [
        record.getMessage()
        for record in caplog.records
        if "no translation" in record.getMessage()
    ]
    assert len(degrade_warnings) == 2  # one per affected mode run
    assert any("khmer mode" in message for message in degrade_warnings)
    assert any("bilingual mode" in message for message in degrade_warnings)
    assert not any("original mode" in message for message in degrade_warnings)

    metadata = json.loads(result.metadata_json or "{}")
    assert metadata["untranslated_segment_count"] == 1
    assert metadata["subtitle_file_count"] == 6


def test_export_worker_skips_when_no_transcript(tmp_path: Path) -> None:
    """A video with no transcript completes as a logged no-op, nothing persisted."""
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"irrelevant")
    video_id = _seed_video(source, audio_codec=None)
    job_id = _seed_job(video_id, stage=Stage.EXPORT)

    result, progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert progress_calls[-1] == 1.0
    assert _list_subtitle_assets(video_id) == []
    assert not _export_media_dir(tmp_path, video_id).exists()
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"subtitle_file_count": 0}


def test_export_worker_skips_when_transcript_has_zero_segments(
    tmp_path: Path,
) -> None:
    """A transcript with zero segments completes with nothing generated."""
    video_id, job_id, _transcript_id = _seed_export_video(tmp_path, [])

    result, _progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.COMPLETED
    assert _list_subtitle_assets(video_id) == []
    assert not _export_media_dir(tmp_path, video_id).exists()
    metadata = json.loads(result.metadata_json or "{}")
    assert metadata == {"subtitle_file_count": 0}


def test_export_worker_validation_failure_persists_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A validation failure reports EXPORT_FAILED with zero rows persisted.

    Forcing the SRT builder to emit empty documents trips the non-empty
    check; all-or-nothing means no new rows AND the video's prior
    canonical subtitle set (row + file) survives untouched — the
    delete-then-insert never began.
    """
    video_id, job_id, _transcript_id = _seed_fully_translated_export_video(tmp_path)
    prior_file = tmp_path / "prior.srt"
    prior_file.write_text("the prior canonical set", encoding="utf-8")
    with session_scope() as session:
        prior_asset = SqliteVideoRepository(session).save_asset(
            Asset(
                video_id=video_id,
                asset_type="subtitle",
                file_path=str(prior_file),
            )
        )
    monkeypatch.setattr(
        "backend.app.workers.export_worker.build_srt", lambda _cues: ""
    )

    result, _progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "EXPORT_FAILED"
    assert result.error_message is not None
    assert "empty" in result.error_message
    surviving = _list_subtitle_assets(video_id)
    assert [asset.id for asset in surviving] == [prior_asset.id]
    assert prior_file.is_file()


def test_export_worker_non_monotonic_segments_fail_validation(
    tmp_path: Path,
) -> None:
    """Out-of-order segment start times trip the monotonic cue check.

    A genuine (unmocked) validation failure: the transcript's sequence
    order disagrees with its timestamps, so every generated file carries
    non-monotonic cue starts — EXPORT_FAILED, nothing persisted.
    """
    video_id, job_id, transcript_id = _seed_export_video(
        tmp_path, [(1_000, 2_000, "late first"), (0, 500, "early second")]
    )
    with session_scope() as session:
        segments = SqliteTranscriptRepository(session).list_segments(transcript_id)
    _seed_export_translation(
        transcript_id, segments[0].id, "late first", _KHMER_HELLO
    )
    _seed_export_translation(
        transcript_id, segments[1].id, "early second", _KHMER_WORLD
    )

    result, _progress_calls = _run_export_worker(job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "EXPORT_FAILED"
    assert result.error_message is not None
    assert "non-monotonic" in result.error_message
    assert _list_subtitle_assets(video_id) == []


def test_export_worker_fails_when_job_record_missing() -> None:
    """A job id with no Job row fails with ``INVALID_MEDIA``."""
    missing_job_id = uuid4()

    result, _progress_calls = _run_export_worker(missing_job_id)

    assert result.outcome is StageOutcome.FAILED
    assert result.error_code == "INVALID_MEDIA"
