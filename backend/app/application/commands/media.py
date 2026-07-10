"""Derived-media maintenance: ``cleanup_derived_media`` (ADR-0017, Phase 17).

Removes ONLY superseded intermediates under one video's own media
directory (``<data_directory>/media/<video_id>/``):

* ``tts/*.wav`` — the original synthesis outputs, orphaned once the
  audio_alignment stage refines each segment's ``TtsOutput`` in place
  to a copy under ``audio_alignment/`` (Phase 15).
* ``*.stretched.wav`` anywhere under the video's media directory —
  ``align_audio``'s intermediate, orphaned on a rare failure window
  (Phase 15).
* ``rendering/*.dub.wav`` and ``rendering/*.filter_complex`` — dub-mix
  intermediates preserved on a FAILED render for diagnostics
  (ADR-0016) and, until this helper, never removed by a later
  successful run.

SAFETY (ADR-0017 Risks: "a cleanup bug is data loss"): the keep-set is
resolved FIRST, from live database rows — every ``Asset.file_path``
for the video, every ``RenderJob.output_path`` for the video's jobs,
and every ``TtsOutput.audio_path`` reachable from the video's
transcripts — and nothing in it is ever deleted, which makes the
delete-set provably disjoint from everything referenced. The keep-set
always wins over the filename patterns: a ``TtsOutput`` still pointing
INTO ``tts/`` (alignment never ran — the graceful-degrade path) keeps
its WAV.

The helper never recurses outside the video's own media directory,
never follows symlinks, treats missing files/directories as a no-op,
and NEVER raises to its caller: every failure is logged and swallowed
(best-effort maintenance, the same posture as ``delete_video``'s
directory removal — never a stage failure). The whole pass is skipped
when ``Settings.preserve_intermediate_media`` is true (part 09's
"unless debugging is enabled").
"""

import contextlib
import logging
import os
from pathlib import Path
from uuid import UUID

from backend.app.config.settings import get_settings
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteTranscriptRepository,
    SqliteTranslationRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope

LOGGER = logging.getLogger(__name__)

_STRETCHED_SUFFIX = ".stretched.wav"


def cleanup_derived_media(video_id: UUID) -> None:
    """Best-effort removal of the video's superseded derived media.

    Never raises (ADR-0017: cleanup is maintenance, never a stage
    failure) — beyond the per-file log-and-swallow inside, even an
    unexpected error in keep-set resolution or directory scanning is
    logged and swallowed here.
    """
    try:
        _cleanup(video_id)
    except Exception:  # noqa: BLE001 - best-effort by ruling; log, never raise
        LOGGER.exception(
            "Derived-media cleanup aborted for video %s (nothing further removed)",
            video_id,
        )


def _cleanup(video_id: UUID) -> None:
    """Resolve the keep-set, then remove the disjoint pattern-matched orphans."""
    settings = get_settings()
    if settings.preserve_intermediate_media:
        LOGGER.info(
            "Derived-media cleanup skipped for video %s: "
            "preserve_intermediate_media is enabled",
            video_id,
        )
        return

    media_dir = settings.data_directory / "media" / str(video_id)
    if media_dir.is_symlink() or not media_dir.is_dir():
        LOGGER.info(
            "Derived-media cleanup no-op for video %s: no media directory",
            video_id,
        )
        return

    # KEEP-SET FIRST (ADR-0017): resolved from live rows before any
    # candidate is even collected, never from filename patterns.
    keep_set = _resolve_keep_set(video_id)

    removed = kept = failed = 0
    for candidate in _delete_candidates(media_dir):
        # Never follow symlinks; a candidate that vanished since the
        # scan is simply skipped (missing files are fine).
        if candidate.is_symlink() or not candidate.is_file():
            kept += 1
            continue
        if _normalized_forms(candidate) & keep_set:
            kept += 1
            continue
        try:
            candidate.unlink(missing_ok=True)
            removed += 1
        except OSError as exc:
            # Application-managed path under data_directory (the
            # list_asset_content / WP-1 logging precedent), not a
            # user-personal path.
            LOGGER.warning(
                "Derived-media cleanup could not remove %s: %s", candidate, exc
            )
            failed += 1

    LOGGER.info(
        "Derived-media cleanup for video %s: removed=%d kept=%d failed=%d",
        video_id,
        removed,
        kept,
        failed,
    )


def _resolve_keep_set(video_id: UUID) -> set[str]:
    """Resolve every live-referenced media path from current database rows.

    Every ``Asset.file_path`` for the video, every ``RenderJob.
    output_path`` for each of the video's jobs, and every ``TtsOutput.
    audio_path`` reachable from EVERY transcript of the video (all
    transcripts, not just the canonical first — a broader keep-set is
    strictly safer). Nothing in this set is ever deleted.
    """
    keep: set[str] = set()
    with session_scope() as session:
        video_repository = SqliteVideoRepository(session)
        for asset in video_repository.list_assets(video_id):
            keep |= _normalized_forms(Path(asset.file_path))
        job_repository = SqliteJobRepository(session)
        for job in job_repository.list_for_video(video_id):
            for render_job in job_repository.list_render_jobs(job.id):
                keep |= _normalized_forms(Path(render_job.output_path))
        transcript_repository = SqliteTranscriptRepository(session)
        translation_repository = SqliteTranslationRepository(session)
        for transcript in transcript_repository.list_for_video(video_id):
            for translation in translation_repository.list_for_transcript(
                transcript.id
            ):
                for output in translation_repository.list_tts_outputs(
                    translation.id
                ):
                    keep |= _normalized_forms(Path(output.audio_path))
    return keep


def _delete_candidates(media_dir: Path) -> list[Path]:
    """Collect pattern-matched delete candidates, strictly inside ``media_dir``.

    Non-recursive globs for the two stage directories (skipped outright
    if the directory itself is a symlink); a ``followlinks=False``
    ``os.walk`` for the stray ``*.stretched.wav`` sweep, so the scan can
    never leave the video's own media tree. Missing directories yield
    nothing.
    """
    candidates: dict[Path, None] = {}

    tts_dir = media_dir / "tts"
    if tts_dir.is_dir() and not tts_dir.is_symlink():
        for path in sorted(tts_dir.glob("*.wav")):
            candidates[path] = None

    rendering_dir = media_dir / "rendering"
    if rendering_dir.is_dir() and not rendering_dir.is_symlink():
        for pattern in ("*.dub.wav", "*.filter_complex"):
            for path in sorted(rendering_dir.glob(pattern)):
                candidates[path] = None

    for dirpath, _dirnames, filenames in os.walk(media_dir, followlinks=False):
        for filename in sorted(filenames):
            if filename.endswith(_STRETCHED_SUFFIX):
                candidates[Path(dirpath) / filename] = None

    return list(candidates)


def _normalized_forms(path: Path) -> set[str]:
    """Every string form under which a path participates in keep-set matching.

    Database rows store paths as strings anchored by the same
    ``settings.data_directory`` this helper walks, so the plain and
    ``normpath`` forms already match like-for-like; the cwd-anchored and
    ``resolve()`` forms additionally bridge relative-vs-absolute and
    symlinked-ancestor differences. Over-matching can only ever KEEP a
    file — the conservative direction.
    """
    text = str(path)
    forms = {text, os.path.normpath(text)}
    forms.add(os.path.normpath(os.path.join(os.getcwd(), text)))
    with contextlib.suppress(OSError):
        forms.add(str(path.resolve()))
    return forms
