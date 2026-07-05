"""Create the part 19 application schema.

Revision ID: 20260706_0002
Revises: 20260703_0001
Create Date: 2026-07-06
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "20260706_0002"
down_revision: str | None = "20260703_0001"
branch_labels: str | None = None
depends_on: str | None = None


def _timestamp_columns() -> list[sa.Column[datetime]]:
    """Return the created_at/updated_at columns required on every table."""
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    """Create every table defined by handbook part 19."""
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("root_path", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("thumbnail_path", sa.String(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
    )
    op.create_index("ix_projects_name", "projects", ["name"])

    op.create_table(
        "videos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("source_path", sa.String(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("fps", sa.Float(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("video_codec", sa.String(), nullable=False),
        sa.Column("audio_codec", sa.String(), nullable=True),
        sa.Column("checksum", sa.String(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_videos"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_videos_project_id_projects",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        sa.UniqueConstraint(
            "project_id", "checksum", name="uq_videos_project_id_checksum"
        ),
    )
    op.create_index("ix_videos_checksum", "videos", ["checksum"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_jobs"),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            name="fk_jobs_video_id_videos",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_jobs_video_id", "jobs", ["video_id"])
    op.create_index("ix_jobs_status", "jobs", ["status"])
    op.create_index("ix_jobs_stage", "jobs", ["stage"])
    op.create_index("ix_jobs_priority", "jobs", ["priority"])

    op.create_table(
        "stage_checkpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_stage_checkpoints"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name="fk_stage_checkpoints_job_id_jobs",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index(
        "ix_stage_checkpoints_job_id_stage",
        "stage_checkpoints",
        ["job_id", "stage"],
    )

    op.create_table(
        "render_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("encoder", sa.String(), nullable=False),
        sa.Column("preset", sa.String(), nullable=False),
        sa.Column("output_path", sa.String(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("render_duration_ms", sa.Integer(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_render_jobs"),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name="fk_render_jobs_job_id_jobs",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_render_jobs_job_id", "render_jobs", ["job_id"])

    op.create_table(
        "transcripts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_transcripts"),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            name="fk_transcripts_video_id_videos",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_transcripts_video_id", "transcripts", ["video_id"])

    op.create_table(
        "speakers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("estimated_gender", sa.String(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_speakers"),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["transcripts.id"],
            name="fk_speakers_transcript_id_transcripts",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        sa.UniqueConstraint(
            "transcript_id", "label", name="uq_speakers_transcript_id_label"
        ),
    )

    op.create_table(
        "transcript_segments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("speaker_id", sa.Uuid(), nullable=True),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_transcript_segments"),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["transcripts.id"],
            name="fk_transcript_segments_transcript_id_transcripts",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["speaker_id"],
            ["speakers.id"],
            name="fk_transcript_segments_speaker_id_speakers",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index(
        "ix_transcript_segments_transcript_id_sequence",
        "transcript_segments",
        ["transcript_id", "sequence"],
    )
    op.create_index(
        "ix_transcript_segments_speaker_id",
        "transcript_segments",
        ["speaker_id"],
    )

    op.create_table(
        "translations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("translated_text", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("reviewed", sa.Boolean(), nullable=False),
        sa.Column("glossary_version", sa.String(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_translations"),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["transcripts.id"],
            name="fk_translations_transcript_id_transcripts",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_translations_transcript_id", "translations", ["transcript_id"])
    op.create_index("ix_translations_provider", "translations", ["provider"])

    op.create_table(
        "voice_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("speaker_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("voice_name", sa.String(), nullable=False),
        sa.Column("pitch", sa.Float(), nullable=True),
        sa.Column("speed", sa.Float(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_voice_assignments"),
        sa.ForeignKeyConstraint(
            ["speaker_id"],
            ["speakers.id"],
            name="fk_voice_assignments_speaker_id_speakers",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index(
        "ix_voice_assignments_speaker_id", "voice_assignments", ["speaker_id"]
    )

    op.create_table(
        "tts_outputs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("translation_id", sa.Uuid(), nullable=False),
        sa.Column("audio_path", sa.String(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_tts_outputs"),
        sa.ForeignKeyConstraint(
            ["translation_id"],
            ["translations.id"],
            name="fk_tts_outputs_translation_id_translations",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_tts_outputs_translation_id", "tts_outputs", ["translation_id"])

    op.create_table(
        "assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("asset_type", sa.String(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_assets"),
        sa.ForeignKeyConstraint(
            ["video_id"],
            ["videos.id"],
            name="fk_assets_video_id_videos",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        sa.CheckConstraint(
            "asset_type IN ('waveform', 'thumbnail', 'subtitle', 'audio', 'preview')",
            name="ck_assets_asset_type",
        ),
    )
    op.create_index("ix_assets_video_id", "assets", ["video_id"])

    op.create_table(
        "settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("value_type", sa.String(), nullable=False),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_settings"),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_settings_project_id_projects",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
    )
    op.create_index("ix_settings_project_id", "settings", ["project_id"])
    op.create_index("ix_settings_key", "settings", ["key"])

    op.create_table(
        "cache_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(), nullable=False),
        sa.Column("cache_type", sa.String(), nullable=False),
        sa.Column("provider", sa.String(), nullable=True),
        sa.Column("checksum", sa.String(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_cache_entries"),
        sa.UniqueConstraint("cache_key", name="uq_cache_entries_cache_key"),
        sa.CheckConstraint(
            "cache_type IN ('transcript', 'translation', 'tts', 'metadata')",
            name="ck_cache_entries_cache_type",
        ),
    )
    op.create_index("ix_cache_entries_expires_at", "cache_entries", ["expires_at"])

    op.create_table(
        "logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("severity", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("context_json", sa.Text(), nullable=True),
        *_timestamp_columns(),
        sa.PrimaryKeyConstraint("id", name="pk_logs"),
    )
    op.create_index("ix_logs_created_at", "logs", ["created_at"])


def downgrade() -> None:
    """Drop every part 19 table in reverse dependency order."""
    op.drop_table("logs")
    op.drop_table("cache_entries")
    op.drop_table("settings")
    op.drop_table("assets")
    op.drop_table("tts_outputs")
    op.drop_table("voice_assignments")
    op.drop_table("translations")
    op.drop_table("transcript_segments")
    op.drop_table("speakers")
    op.drop_table("transcripts")
    op.drop_table("render_jobs")
    op.drop_table("stage_checkpoints")
    op.drop_table("jobs")
    op.drop_table("videos")
    op.drop_table("projects")
