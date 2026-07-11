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


class ExportNotReadyError(Exception):
    """Raised when a user export targets a video with no completed render.

    Maps to the ``EXPORT_NOT_READY`` code (ADR-0018): recoverable — the
    user can run the pipeline and try again.
    """

    def __init__(self, video_id: UUID) -> None:
        super().__init__(f"Video {video_id} has no completed render to export")
        self.video_id = video_id


class UnknownSettingKeyError(Exception):
    """Raised when a settings update references a non-whitelisted key.

    Maps to the ``UNKNOWN_SETTING_KEY`` 422 code (ADR-0019): only
    registry-whitelisted keys may be stored, so unregistered ``Settings``
    fields and arbitrary strings are both rejected.
    """

    def __init__(self, key: str) -> None:
        super().__init__(f"Unknown setting key: {key}")
        self.key = key


class InvalidSettingValueError(Exception):
    """Raised when a settings update value fails its field's validation.

    Maps to the ``INVALID_SETTING_VALUE`` 422 code (ADR-0019). Carries
    only the key — never the rejected value, which is user input.
    """

    def __init__(self, key: str) -> None:
        super().__init__(f"Invalid value for setting: {key}")
        self.key = key


class ExportDestinationError(Exception):
    """Raised when a user export's destination fails path validation.

    Carries only the validator's short, generic ``reason`` (part 15:
    never log or echo full user paths).
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ProviderNotFoundError(Exception):
    """Raised when ``POST /providers/test`` names an unregistered provider id.

    Maps to the ``PROVIDER_NOT_FOUND`` 404 code (ADR-0019, WP-2) — the
    same extension-code convention as ``JOB_NOT_FOUND``/
    ``EXPORT_DESTINATION_INVALID``. Distinct from
    ``ProviderNotRegisteredError`` (``backend.app.providers.registry``),
    which signals a missing *category* registration, an internal wiring
    bug never reachable from this request.
    """

    def __init__(self, provider_id: str) -> None:
        super().__init__(f"No provider registered with id {provider_id!r}")
        self.provider_id = provider_id
