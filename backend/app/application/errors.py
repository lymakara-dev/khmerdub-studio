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
