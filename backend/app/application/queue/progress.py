"""Progress payload construction (part 20, Progress Payload)."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ProgressPayload:
    """The part 20 progress-event fields, before wire serialization."""

    job_id: UUID
    stage: str
    percentage: float
    elapsed_ms: int
    eta_ms: int | None
    provider: str | None
    status: str

    def to_event_payload(self) -> dict[str, object]:
        """Render the camelCase fields the ``progress.updated`` event carries."""
        return {
            "jobId": str(self.job_id),
            "stage": self.stage,
            "percentage": self.percentage,
            "elapsedMs": self.elapsed_ms,
            "etaMs": self.eta_ms,
            "provider": self.provider,
            "status": self.status,
        }
