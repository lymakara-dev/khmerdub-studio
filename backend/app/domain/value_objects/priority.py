"""Priority encoding onto the part 19 ``jobs.priority`` integer column."""

from enum import IntEnum


class Priority(IntEnum):
    """Named priority levels mapped onto ADR-0008's spaced integers.

    Higher values are selected first; gaps between levels allow future
    levels to be inserted without renumbering existing jobs.
    """

    LOW = 0
    NORMAL = 10
    HIGH = 20
    CRITICAL = 30

    @classmethod
    def default(cls) -> "Priority":
        """Return the default priority assigned to new jobs (ADR-0008)."""
        return cls.NORMAL
