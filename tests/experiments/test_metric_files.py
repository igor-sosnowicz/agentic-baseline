"""Offline tests for benchmark metric artifact payloads (m2 / M4 / m6)."""

from __future__ import annotations

import json
from pathlib import Path

from agentic_baseline.evaluation import (
    BenchmarkDiagnostics,
    BenchmarkMetrics,
)
from agentic_baseline.experiments.compare import (
    DIAGNOSTIC_NAMES,
    QUALITY_METRIC_NAMES,
)
from agentic_baseline.experiments.orchestrator import (
    _benchmark_metrics_for_result,
    _evaluate_saved_report,
    _merge_benchmark_metrics,
)


def _evaluated_data() -> dict:
    data: dict = {"benchmark_status": "evaluated"}
    data.update({name: 0.5 for name in QUALITY_METRIC_NAMES})
    data.update({name: 2 for name in DIAGNOSTIC_NAMES})
    data["benchmark_match_mode"] = "fuzzy"
    data["golden_dataset_version"] = "1.0.0"
    return data


def test_metric_names_match_schemas() -> None:
    assert QUALITY_METRIC_NAMES == list(BenchmarkMetrics.model_fields)
    assert DIAGNOSTIC_NAMES == list(BenchmarkDiagnostics.model_fields)
    assert len(QUALITY_METRIC_NAMES) == 7
    assert len(DIAGNOSTIC_NAMES) == 6


def test_benchmark_metrics_for_result_has_seven_plus_six_keys() -> None:
    metrics = _benchmark_metrics_for_result(_evaluated_data())

    assert set(metrics) == set(QUALITY_METRIC_NAMES) | set(DIAGNOSTIC_NAMES)
    assert len(metrics) == 13


def test_merge_benchmark_metrics_adds_metrics_and_provenance() -> None:
    target: dict = {"run_id": "r1"}

    _merge_benchmark_metrics(target, _evaluated_data())

    assert target["benchmark_status"] == "evaluated"
    for name in QUALITY_METRIC_NAMES:
        assert target[name] == 0.5
    for name in DIAGNOSTIC_NAMES:
        assert target[name] == 2
    assert target["benchmark_match_mode"] == "fuzzy"
    assert target["golden_dataset_version"] == "1.0.0"


def test_merge_report_invalid_writes_no_benchmark_metrics() -> None:
    target: dict = {"run_id": "r1"}

    _merge_benchmark_metrics(
        target,
        {
            "benchmark_status": "report_invalid",
            "benchmark_error": "bad report",
        },
    )

    assert target["benchmark_status"] == "report_invalid"
    assert target["benchmark_error"] == "bad report"
    for name in [*QUALITY_METRIC_NAMES, *DIAGNOSTIC_NAMES]:
        assert name not in target
    assert "benchmark_match_mode" not in target
    assert "golden_dataset_version" not in target


def test_evaluate_saved_report_invalid_schema_is_report_invalid(
    tmp_path: Path,
) -> None:
    golden = tmp_path / "argument-annotations.json"
    golden.write_text(
        json.dumps(
            {
                "version": "1.0.0",
                "arguments": [],
                "relations": [],
            }
        ),
        encoding="utf-8",
    )
    # Fails ``Report.model_validate`` (extra/required fields).
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            {
                "title": "Report",
                "summary": "Summary",
                "arguments": [{"id": "A1", "claim": "x", "unexpected": True}],
            }
        ),
        encoding="utf-8",
    )

    result = _evaluate_saved_report(report, golden, "fuzzy")

    assert result["benchmark_status"] == "report_invalid"
    assert "benchmark_error" in result
    for name in QUALITY_METRIC_NAMES:
        assert name not in result
