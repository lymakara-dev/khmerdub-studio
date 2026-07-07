"""Real ``validate`` stage worker (ADR-0010).

Confirms a video's source file still exists and is a readable regular
file before any heavy work starts — the file may have been moved or
deleted between import and the user pressing Start. Does not re-run
FFprobe (already done at import) or check disk space (already the
``ResourceManager``'s job); duplicating either would be dead work.
"""

import asyncio
import logging
import os
import time
from uuid import UUID

from backend.app.domain.value_objects.stage import Stage
from backend.app.infrastructure.database.repositories import (
    SqliteJobRepository,
    SqliteVideoRepository,
)
from backend.app.infrastructure.database.session import session_scope
from backend.app.infrastructure.filesystem.path_validation import (
    PathValidationError,
    validate_media_path,
)
from backend.app.workers.context import StageContext
from backend.app.workers.stage import StageOutcome, StageResult, StageWorker

LOGGER = logging.getLogger(__name__)

_SOURCE_FILE_MISSING = "SOURCE_FILE_MISSING"


class _SourceUnavailable(Exception):
    """Internal signal: the job's video/source file cannot be validated."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _check_source_path(job_id: UUID) -> None:
    """Load the job's video and confirm its source file is readable.

    Raises :class:`_SourceUnavailable` for every failure case (missing
    job/video record, missing/unreadable source file) so ``run`` can
    report a single, uniform ``StageResult``.
    """
    with session_scope() as session:
        job = SqliteJobRepository(session).get(job_id)
        if job is None:
            raise _SourceUnavailable("job record not found")
        video = SqliteVideoRepository(session).get(job.video_id)
    if video is None:
        raise _SourceUnavailable("video record not found")

    try:
        resolved = validate_media_path(video.source_path)
    except PathValidationError as exc:
        raise _SourceUnavailable(exc.reason) from exc

    if not os.access(resolved, os.R_OK):
        raise _SourceUnavailable("source file is not readable")


class ValidateWorker(StageWorker):
    """Confirms the job's source video is still present and readable."""

    stage = Stage.VALIDATE

    async def run(self, context: StageContext) -> StageResult:
        """Validate the source file, bridging the sync DB/filesystem work."""
        start = time.monotonic()
        context.report_progress(0.0)
        try:
            await asyncio.to_thread(_check_source_path, context.job_id)
        except _SourceUnavailable as exc:
            LOGGER.warning(
                "Validate stage failed for job %s: %s", context.job_id, exc.reason
            )
            return StageResult(
                outcome=StageOutcome.FAILED,
                duration_ms=_elapsed_ms(start),
                error_code=_SOURCE_FILE_MISSING,
                error_message=exc.reason,
            )

        context.report_progress(1.0)
        LOGGER.info("Validate stage completed for job %s", context.job_id)
        return StageResult(
            outcome=StageOutcome.COMPLETED, duration_ms=_elapsed_ms(start)
        )


def _elapsed_ms(start: float) -> int:
    """Milliseconds elapsed since ``start`` (a ``time.monotonic()`` reading)."""
    return int((time.monotonic() - start) * 1000)
