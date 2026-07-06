"""Pure domain errors.

Domain errors never depend on frameworks (FastAPI, SQLAlchemy); they carry
only the information needed to explain why a business rule rejected an
operation (part 04, Error Handling).
"""


class InvalidJobTransitionError(Exception):
    """Raised when a job lifecycle transition violates the state machine."""

    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"Cannot transition job from {current!r} to {target!r}")
        self.current = current
        self.target = target
