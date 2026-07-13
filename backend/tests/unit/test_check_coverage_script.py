"""Tests for the backend per-layer coverage gate (ADR-0021)."""

import json
from pathlib import Path

import pytest

from scripts.check_coverage import BucketResult, evaluate_buckets, main


def _write_coverage_json(
    tmp_path: Path, files: dict[str, tuple[int, int]]
) -> Path:
    """Write a minimal coverage.py JSON report.

    ``files`` maps a file path to ``(covered_lines, num_statements)``.
    """
    payload = {
        "files": {
            path: {
                "summary": {
                    "covered_lines": covered,
                    "num_statements": total,
                }
            }
            for path, (covered, total) in files.items()
        }
    }
    coverage_path = tmp_path / "coverage.json"
    coverage_path.write_text(json.dumps(payload))
    return coverage_path


def test_evaluate_buckets_sums_per_layer_and_flags_failure(
    tmp_path: Path,
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (90, 100),
            "backend/app/application/queue/scheduler.py": (80, 100),
            "backend/app/infrastructure/database/session.py": (70, 100),
            "backend/app/providers/translation.py": (70, 100),
        },
    )

    results = {result.name: result for result in evaluate_buckets(coverage_path)}

    assert results["domain"].percent == 90.0
    assert results["domain"].ok is True
    assert results["application"].percent == 80.0
    assert results["application"].ok is False
    assert results["infrastructure"].covered_lines == 140
    assert results["infrastructure"].total_lines == 200
    assert results["infrastructure"].percent == 70.0
    assert results["infrastructure"].ok is False


def test_evaluate_buckets_ignores_files_outside_the_three_layers(
    tmp_path: Path,
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (100, 100),
            "backend/app/main.py": (0, 50),
        },
    )

    results = {result.name: result for result in evaluate_buckets(coverage_path)}

    assert results["domain"].percent == 100.0
    assert results["application"].total_lines == 0
    assert results["application"].percent == 100.0
    assert results["application"].ok is True


def test_bucket_result_percent_is_100_when_a_layer_has_no_statements() -> None:
    result = BucketResult(
        name="application", covered_lines=0, total_lines=0, threshold=85.0
    )

    assert result.percent == 100.0
    assert result.ok is True


def test_main_returns_nonzero_and_prints_fail_when_a_layer_misses_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path, {"backend/app/domain/entities/job.py": (50, 100)}
    )

    exit_code = main([str(coverage_path)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "FAIL domain" in captured.out


def test_main_returns_zero_when_every_bucket_meets_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    coverage_path = _write_coverage_json(
        tmp_path,
        {
            "backend/app/domain/entities/job.py": (95, 100),
            "backend/app/application/queue/scheduler.py": (90, 100),
            "backend/app/workers/tts_worker.py": (80, 100),
        },
    )

    exit_code = main([str(coverage_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "OK domain" in captured.out
    assert "OK application" in captured.out
    assert "OK infrastructure" in captured.out
