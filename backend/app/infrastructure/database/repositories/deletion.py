"""Ordered delete helpers honouring the schema-wide RESTRICT rules.

Every foreign key is ``ON DELETE RESTRICT`` (WP-1 lead ruling), so the
repositories own legitimate delete ordering: dependent rows are removed
before their parents, all inside the caller's transaction so a failure
rolls the whole subtree delete back.
"""

from uuid import UUID

from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.database import models

_UuidSelect = Select[tuple[UUID]]


def delete_transcript_subtrees(
    session: Session, transcript_ids: _UuidSelect
) -> None:
    """Delete transcripts and their dependents in dependency order."""
    translation_ids = select(models.Translation.id).where(
        models.Translation.transcript_id.in_(transcript_ids)
    )
    speaker_ids = select(models.Speaker.id).where(
        models.Speaker.transcript_id.in_(transcript_ids)
    )
    session.execute(
        delete(models.TtsOutput).where(
            models.TtsOutput.translation_id.in_(translation_ids)
        )
    )
    session.execute(
        delete(models.Translation).where(models.Translation.id.in_(translation_ids))
    )
    session.execute(
        delete(models.VoiceAssignment).where(
            models.VoiceAssignment.speaker_id.in_(speaker_ids)
        )
    )
    session.execute(
        delete(models.TranscriptSegment).where(
            models.TranscriptSegment.transcript_id.in_(transcript_ids)
        )
    )
    session.execute(delete(models.Speaker).where(models.Speaker.id.in_(speaker_ids)))
    session.execute(
        delete(models.Transcript).where(models.Transcript.id.in_(transcript_ids))
    )


def delete_job_subtrees(session: Session, job_ids: _UuidSelect) -> None:
    """Delete jobs and their dependents in dependency order."""
    session.execute(
        delete(models.RenderJob).where(models.RenderJob.job_id.in_(job_ids))
    )
    session.execute(
        delete(models.StageCheckpoint).where(
            models.StageCheckpoint.job_id.in_(job_ids)
        )
    )
    session.execute(delete(models.Job).where(models.Job.id.in_(job_ids)))


def delete_video_subtrees(session: Session, video_ids: _UuidSelect) -> None:
    """Delete videos and their dependents in dependency order."""
    job_ids = select(models.Job.id).where(models.Job.video_id.in_(video_ids))
    transcript_ids = select(models.Transcript.id).where(
        models.Transcript.video_id.in_(video_ids)
    )
    delete_job_subtrees(session, job_ids)
    delete_transcript_subtrees(session, transcript_ids)
    session.execute(delete(models.Asset).where(models.Asset.video_id.in_(video_ids)))
    session.execute(delete(models.Video).where(models.Video.id.in_(video_ids)))


def delete_project_subtree(session: Session, project_id: UUID) -> None:
    """Delete a project and its dependents in dependency order."""
    video_ids = select(models.Video.id).where(models.Video.project_id == project_id)
    delete_video_subtrees(session, video_ids)
    session.execute(
        delete(models.Setting).where(models.Setting.project_id == project_id)
    )
    session.execute(delete(models.Project).where(models.Project.id == project_id))
