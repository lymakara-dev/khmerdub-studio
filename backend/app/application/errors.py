"""Application-layer errors shared by use cases."""

from uuid import UUID


class ProjectNotFoundError(Exception):
    """Raised when a use case references a project that does not exist."""

    def __init__(self, project_id: UUID) -> None:
        super().__init__(f"Project {project_id} does not exist")
        self.project_id = project_id


class JobNotFoundError(Exception):
    """Raised when a use case references a job that does not exist."""

    def __init__(self, job_id: UUID) -> None:
        super().__init__(f"Job {job_id} does not exist")
        self.job_id = job_id


class VideoNotFoundError(Exception):
    """Raised when a use case references a video that does not exist."""

    def __init__(self, video_id: UUID) -> None:
        super().__init__(f"Video {video_id} does not exist")
        self.video_id = video_id


class TranscriptNotFoundError(Exception):
    """Raised when a use case references a transcript that does not exist."""

    def __init__(self, transcript_id: UUID) -> None:
        super().__init__(f"Transcript {transcript_id} does not exist")
        self.transcript_id = transcript_id


class TranslationNotFoundError(Exception):
    """Raised when a use case references a translation that does not exist."""

    def __init__(self, translation_id: UUID) -> None:
        super().__init__(f"Translation {translation_id} does not exist")
        self.translation_id = translation_id
