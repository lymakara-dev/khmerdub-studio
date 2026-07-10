"""User-export use case: ``POST /videos/{id}/export`` (Phase 18 WP-2).

The interactive half of ADR-0018's two export surfaces: produce the
user's chosen deliverables into a user-chosen folder, on demand, from
artifacts that already exist — the rendered MP4 (ADR-0016) and the
export STAGE's mode-named subtitle files. Nothing is ever re-encoded
here: ``mp4`` is a byte copy of the rendered MP4, ``mov``/``mkv`` are
``-c copy`` remuxes of it, ``wav``/``mp3`` extract its dub audio track,
and ``srt``/``vtt`` copy the requested mode's subtitle file.

Request-level preconditions fail the whole call: the video must exist,
the destination must pass part 15's export-path validation (absolute,
existing, writable directory, no traversal — mirroring the import
rules), and the video must have a completed ``RenderJob``
(:class:`ExportNotReadyError` → ``EXPORT_NOT_READY``, ADR-0018).
Everything after that is PER-ARTIFACT partial success (ADR-0009's batch
posture): one artifact's failure — a missing subtitle file for the
requested mode, an exotic remux refusal, a validation miss — never
blocks the others.

Every produced file is validated BEFORE being reported successful (DoD:
"All exports validated"): ffprobe for media files (readable container,
streams present) and a non-empty read-back for subtitle text; a file
that fails validation is removed best-effort and its artifact reported
failed. Overwriting an existing file in the destination is the expected
export UX (ADR-0018 Risks) — allowed, and reported per artifact via
``overwritten``. Files written to the user's folder are NOT tracked as
``Asset`` rows — they leave the app's management (ADR-0018).
"""

import contextlib
import logging
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

from backend.app.application.errors import (
    ExportDestinationError,
    ExportNotReadyError,
    VideoNotFoundError,
)
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.ffmpeg.audio_export import (
    AudioExportError,
    export_mp3_audio,
    export_wav_audio,
    validate_audio_export,
)
from backend.app.infrastructure.ffmpeg.probe import MediaProbeError, probe_media
from backend.app.infrastructure.ffmpeg.remux import RemuxError, remux_media
from backend.app.infrastructure.filesystem.path_validation import (
    PathValidationError,
    validate_export_directory,
)

LOGGER = logging.getLogger(__name__)

ExportArtifact = Literal["mp4", "mov", "mkv", "wav", "mp3", "srt", "vtt"]
SubtitleMode = Literal["original", "khmer", "bilingual"]

_MEDIA_ARTIFACTS: frozenset[str] = frozenset({"mp4", "mov", "mkv", "wav", "mp3"})
_SUBTITLE_ARTIFACTS: frozenset[str] = frozenset({"srt", "vtt"})

_SUBTITLE_ASSET_TYPE = "subtitle"

_RENDERED_FILE_MISSING = "rendered video file is missing"
_SUBTITLE_FILE_MISSING = "no subtitle file exists for the requested mode"


@dataclass(frozen=True, slots=True)
class ArtifactResult:
    """Outcome of one requested artifact (ADR-0009's per-item shape).

    ``filename`` is the output's name inside the destination folder;
    ``overwritten`` reports whether a file of that name already existed
    there before this export (ADR-0018 Risks: overwrite is the expected
    UX, documented in the response); ``reason`` is a short, generic
    failure description — never a user path — and ``None`` on success.
    """

    artifact: str
    success: bool
    filename: str
    overwritten: bool
    reason: str | None


@dataclass(frozen=True, slots=True)
class ExportResult:
    """Per-artifact outcome of a user export, in request order."""

    artifacts: list[ArtifactResult]


def export_video(
    video_id: UUID,
    destination_path: str,
    artifacts: Sequence[ExportArtifact],
    subtitle_mode: SubtitleMode = "khmer",
) -> ExportResult:
    """Produce the requested artifacts into the destination folder.

    Raises :class:`VideoNotFoundError` for an unknown video,
    :class:`ExportDestinationError` when the destination fails part 15
    validation, and :class:`ExportNotReadyError` when the video has no
    completed render. Every other failure is per-artifact (ADR-0009).
    """
    with session_scope() as session:
        video = SqliteVideoRepository(session).get(video_id)
    if video is None:
        raise VideoNotFoundError(video_id)

    try:
        destination = validate_export_directory(destination_path)
    except PathValidationError as exc:
        LOGGER.warning(
            "Export destination rejected for video %s: %s", video_id, exc.reason
        )
        raise ExportDestinationError(exc.reason) from exc

    rendered_path = _find_completed_render_output(video_id)
    if rendered_path is None:
        raise ExportNotReadyError(video_id)

    subtitle_paths = _load_subtitle_paths(video_id)
    stem = Path(video.filename).stem

    results = [
        _export_one_artifact(
            artifact,
            destination=destination,
            stem=stem,
            rendered_path=rendered_path,
            source_duration_ms=video.duration_ms,
            subtitle_paths=subtitle_paths,
            subtitle_mode=subtitle_mode,
        )
        for artifact in artifacts
    ]

    succeeded = sum(1 for result in results if result.success)
    LOGGER.info(
        "User export for video %s: %d artifact(s) requested, "
        "%d succeeded, %d failed",
        video_id,
        len(results),
        succeeded,
        len(results) - succeeded,
    )
    return ExportResult(artifacts=results)


def _find_completed_render_output(video_id: UUID) -> Path | None:
    """Return the newest completed render's output path, if any exists.

    Scans every job of the video (``list_for_video`` orders by creation
    time, as does ``list_render_jobs``), so the LAST completed row seen
    is the most recent render — the one canonical deliverable per job
    that ADR-0016's replacement persistence guarantees.
    """
    output_path: Path | None = None
    with session_scope() as session:
        repository = SqliteJobRepository(session)
        for job in repository.list_for_video(video_id):
            for render_job in repository.list_render_jobs(job.id):
                if render_job.completed:
                    output_path = Path(render_job.output_path)
    return output_path


def _load_subtitle_paths(video_id: UUID) -> dict[str, Path]:
    """Return the video's subtitle asset paths keyed by file name.

    The export stage names its files ``<mode>.<srt|vtt>`` (WP-1's
    binding ruling), so the file name alone identifies mode and format.
    """
    with session_scope() as session:
        assets = SqliteVideoRepository(session).list_assets(video_id)
    return {
        Path(asset.file_path).name: Path(asset.file_path)
        for asset in assets
        if asset.asset_type == _SUBTITLE_ASSET_TYPE
    }


def _output_filename(artifact: str, stem: str, subtitle_mode: str) -> str:
    """Return the artifact's output name (ADR-0018 naming)."""
    if artifact in _SUBTITLE_ARTIFACTS:
        return f"{stem}.{subtitle_mode}.{artifact}"
    return f"{stem}.{artifact}"


def _export_one_artifact(
    artifact: str,
    *,
    destination: Path,
    stem: str,
    rendered_path: Path,
    source_duration_ms: int,
    subtitle_paths: dict[str, Path],
    subtitle_mode: str,
) -> ArtifactResult:
    """Produce and validate one artifact; never raises (ADR-0009)."""
    filename = _output_filename(artifact, stem, subtitle_mode)
    target = destination / filename
    overwritten = target.exists()

    reason = _produce_artifact(
        artifact,
        target=target,
        rendered_path=rendered_path,
        source_duration_ms=source_duration_ms,
        subtitle_paths=subtitle_paths,
        subtitle_mode=subtitle_mode,
    )
    if reason is None:
        reason = _validate_artifact(artifact, target)
        if reason is not None:
            # An invalid output must not linger in the user's folder.
            with contextlib.suppress(OSError):
                target.unlink(missing_ok=True)

    if reason is not None:
        LOGGER.warning(
            "Export artifact %s failed: %s (overwritten=%s)",
            artifact,
            reason,
            overwritten,
        )
    return ArtifactResult(
        artifact=artifact,
        success=reason is None,
        filename=filename,
        overwritten=overwritten,
        reason=reason,
    )


def _produce_artifact(
    artifact: str,
    *,
    target: Path,
    rendered_path: Path,
    source_duration_ms: int,
    subtitle_paths: dict[str, Path],
    subtitle_mode: str,
) -> str | None:
    """Write one artifact into the destination; a reason on failure."""
    if artifact in _MEDIA_ARTIFACTS and not rendered_path.is_file():
        return _RENDERED_FILE_MISSING

    try:
        if artifact == "mp4":
            shutil.copyfile(rendered_path, target)
        elif artifact in {"mov", "mkv"}:
            remux_media(
                rendered_path, target, source_duration_ms=source_duration_ms
            )
        elif artifact == "wav":
            export_wav_audio(
                rendered_path, target, source_duration_ms=source_duration_ms
            )
        elif artifact == "mp3":
            export_mp3_audio(
                rendered_path, target, source_duration_ms=source_duration_ms
            )
        else:  # srt / vtt: copy the stage's mode-named file
            source = subtitle_paths.get(f"{subtitle_mode}.{artifact}")
            if source is None or not source.is_file():
                return _SUBTITLE_FILE_MISSING
            shutil.copyfile(source, target)
    except (RemuxError, AudioExportError) as exc:
        return exc.reason
    except OSError:
        return "file could not be written to the destination"
    return None


def _validate_artifact(artifact: str, target: Path) -> str | None:
    """Validate one produced file before reporting it successful.

    Container artifacts must ffprobe as a readable file with a video AND
    an audio stream (``probe_media`` enforces the former; the rendered
    MP4 always carries the dub track, so its copies/remuxes must too).
    Audio artifacts must ffprobe with at least one audio stream.
    Subtitle artifacts must read back as non-empty UTF-8 text.
    """
    try:
        if artifact in {"mp4", "mov", "mkv"}:
            probed = probe_media(target)
            if probed.audio_codec is None:
                return "no audio stream found"
        elif artifact in {"wav", "mp3"}:
            return validate_audio_export(target)
        else:  # srt / vtt
            if not target.read_text(encoding="utf-8").strip():
                return "exported subtitle file is empty"
    except MediaProbeError as exc:
        return exc.reason
    except (OSError, UnicodeDecodeError):
        return "exported file could not be read back"
    return None
