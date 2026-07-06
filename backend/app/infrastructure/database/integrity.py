"""Database integrity checks and cache cleanup (part 19, Integrity Checks)."""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Engine, delete, exists, func, select

from backend.app.infrastructure.database.base import Base
from backend.app.infrastructure.database.models import CacheEntry
from backend.app.infrastructure.database.models.mixins import utc_now

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ForeignKeyViolation:
    """A row whose foreign key references a missing parent row."""

    table: str
    row_id: int | None
    referenced_table: str
    constraint_index: int


@dataclass(frozen=True)
class ForeignKeyCheckResult:
    """Outcome of a database-wide foreign key check."""

    violations: tuple[ForeignKeyViolation, ...]

    @property
    def is_clean(self) -> bool:
        """Return True when no violations were found."""
        return not self.violations


@dataclass(frozen=True)
class OrphanReport:
    """Orphaned rows found for one foreign key relationship."""

    table: str
    column: str
    referenced_table: str
    row_count: int


@dataclass(frozen=True)
class OrphanDetectionResult:
    """Outcome of a schema-wide orphan detection pass."""

    orphans: tuple[OrphanReport, ...]

    @property
    def is_clean(self) -> bool:
        """Return True when no orphaned rows were found."""
        return not self.orphans


@dataclass(frozen=True)
class CacheCleanupResult:
    """Outcome of an expired cache entry purge."""

    removed_count: int


def check_foreign_keys(engine: Engine) -> ForeignKeyCheckResult:
    """Report rows that violate foreign key constraints.

    Runs SQLite's ``PRAGMA foreign_key_check`` across the whole database;
    only SQLite is supported today.
    """
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
    violations = tuple(
        ForeignKeyViolation(
            table=str(row[0]),
            row_id=int(row[1]) if row[1] is not None else None,
            referenced_table=str(row[2]),
            constraint_index=int(row[3]),
        )
        for row in rows
    )
    if violations:
        LOGGER.warning("Foreign key check found %d violation(s)", len(violations))
    else:
        LOGGER.info("Foreign key check found no violations")
    return ForeignKeyCheckResult(violations=violations)


def find_orphan_rows(engine: Engine) -> OrphanDetectionResult:
    """Find rows whose foreign key targets are missing.

    With the schema-wide RESTRICT delete rules this should always be
    clean; the check exists to detect corruption (part 19, Integrity
    Checks). Nullable foreign keys count only when set to a value.
    """
    reports: list[OrphanReport] = []
    with engine.connect() as connection:
        for table in Base.metadata.sorted_tables:
            for constraint in table.foreign_key_constraints:
                foreign_key = next(iter(constraint.elements))
                column = foreign_key.parent
                target = foreign_key.column
                statement = (
                    select(func.count())
                    .select_from(table)
                    .where(column.is_not(None), ~exists().where(target == column))
                )
                row_count = int(connection.execute(statement).scalar_one())
                if row_count > 0:
                    LOGGER.warning(
                        "Orphan detection found %d row(s) in %s.%s missing %s",
                        row_count,
                        table.name,
                        column.name,
                        target.table.name,
                    )
                    reports.append(
                        OrphanReport(
                            table=table.name,
                            column=column.name,
                            referenced_table=target.table.name,
                            row_count=row_count,
                        )
                    )
    if not reports:
        LOGGER.info("Orphan detection found no orphaned rows")
    return OrphanDetectionResult(orphans=tuple(reports))


def clean_expired_cache_entries(
    engine: Engine, now: datetime | None = None
) -> CacheCleanupResult:
    """Delete cache entries whose expiry timestamp has passed.

    Expired cache entries are the only data eligible for automatic purge
    (part 11, Data Retention); no other table is ever touched. Entries
    without an expiry timestamp are kept.
    """
    cutoff = now if now is not None else utc_now()
    statement = delete(CacheEntry).where(
        CacheEntry.expires_at.is_not(None),
        CacheEntry.expires_at < cutoff,
    )
    with engine.begin() as connection:
        result = connection.execute(statement)
    removed_count = int(result.rowcount)
    LOGGER.info("Expired cache cleanup removed %d entry(ies)", removed_count)
    return CacheCleanupResult(removed_count=removed_count)
