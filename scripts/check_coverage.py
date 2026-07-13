"""Backend per-layer coverage gate (ADR-0021).

Reads a ``coverage json`` report (Task 1's ``pyproject.toml`` wiring
scopes it to ``backend/app``) and enforces the three per-layer
thresholds handbook part 14 names: domain >= 90%, application >= 85%,
and every other ``backend/app`` subpackage (adapters/entry points, not
core logic — providers, workers, api, config, infrastructure itself)
folded into one infrastructure bucket >= 75%. Invoked by
``.github/workflows/ci.yml`` (Task 3) as
``python scripts/check_coverage.py coverage.json``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

_THRESHOLDS: dict[str, float] = {
    "domain": 90.0,
    "application": 85.0,
    "infrastructure": 75.0,
}

_INFRASTRUCTURE_PREFIXES: tuple[str, ...] = (
    "backend/app/infrastructure/",
    "backend/app/providers/",
    "backend/app/workers/",
    "backend/app/api/",
    "backend/app/config/",
)


@dataclass(frozen=True, slots=True)
class BucketResult:
    """One layer's summed coverage against its threshold."""

    name: str
    covered_lines: int
    total_lines: int
    threshold: float

    @property
    def percent(self) -> float:
        """Return covered-line percentage; a layer with no statements is 100%."""
        if self.total_lines == 0:
            return 100.0
        return (self.covered_lines / self.total_lines) * 100.0

    @property
    def ok(self) -> bool:
        """Return whether this layer meets its threshold."""
        return self.percent >= self.threshold


def _bucket_for(file_path: str) -> str | None:
    """Return which coverage bucket a ``backend/app``-relative path belongs to."""
    if file_path.startswith("backend/app/domain/"):
        return "domain"
    if file_path.startswith("backend/app/application/"):
        return "application"
    if any(file_path.startswith(prefix) for prefix in _INFRASTRUCTURE_PREFIXES):
        return "infrastructure"
    return None


def evaluate_buckets(coverage_json_path: Path) -> list[BucketResult]:
    """Sum a coverage.py JSON report's files into the three layer buckets."""
    data = json.loads(coverage_json_path.read_text())
    totals: dict[str, tuple[int, int]] = {name: (0, 0) for name in _THRESHOLDS}
    for file_path, file_data in data["files"].items():
        bucket = _bucket_for(file_path.replace("\\", "/"))
        if bucket is None:
            continue
        summary = file_data["summary"]
        covered, total = totals[bucket]
        totals[bucket] = (
            covered + summary["covered_lines"],
            total + summary["num_statements"],
        )
    return [
        BucketResult(
            name=name,
            covered_lines=covered,
            total_lines=total,
            threshold=_THRESHOLDS[name],
        )
        for name, (covered, total) in totals.items()
    ]


def main(argv: list[str] | None = None) -> int:
    """Print each bucket's result; return 1 if any bucket misses its threshold."""
    args = argv if argv is not None else sys.argv[1:]
    coverage_json_path = Path(args[0] if args else "coverage.json")
    results = evaluate_buckets(coverage_json_path)
    failed = False
    for result in results:
        status = "OK" if result.ok else "FAIL"
        print(
            f"{status} {result.name}: {result.percent:.1f}% "
            f"(threshold {result.threshold:.0f}%, "
            f"{result.covered_lines}/{result.total_lines} lines)"
        )
        if not result.ok:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
