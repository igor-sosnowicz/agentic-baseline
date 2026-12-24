"""Offline tests for benchmark metric integration in the orchestrator.

Pure logic tests — no API keys, no LLM calls, no network.
"""

from __future__ import annotations

import json
from pathlib import Path

from agentic_baseline.experiments.orchestrator import _evaluate_saved_report

QUALITY_METRIC_NAMES = [
    "IoU_for_argument_extraction",
    "argument_level_precision",
    "argument_level_recall",
    "argument_level_f1",
    "pair_level_precision",
    "pair_level_recall",
    "pair_level_f1",
]

DIAGNOSTIC_NAMES = [
    "predicted_arguments",
    "golden_arguments",
    "matched_arguments",
    "predicted_pairs",
    "golden_pairs",
    "matched_pairs",
]


def _write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _golden_annotation() -> dict:
    return {
        "version": "test-1.0.0",
        "arguments": [
            {
                "id": 1,
                "claim": {"text": "Cats are better than dogs."},
                "evidence": [
                    {"text": "Cats are independent."},
                ],
            },
            {
                "id": 2,
                "claim": {"text": "Dogs are better than cats."},
                "evidence": [
                    {"text": "Dogs are loyal."},
                ],
            },
        ],
        "relations": [{"a": 1, "b": 2}],
    }


def _saved_report() -> dict:
    return {
        "title": "Fake report",
        "summary": "A tiny report used to test offline metric integration.",
        "arguments": [
            {
                "id": "A1",
                "claim": "Cats are better than dogs.",
                "evidence": [
                    "Cats are independent.",
                ],
                "style": "direct",
            },
            {
                "id": "A2",
                "claim": "Dogs are better than cats.",
                "evidence": [
                    "Dogs are loyal.",
                ],
                "style": "direct",
            },
        ],
        "relations": [
            {
                "source_argument_id": "A2",
                "target_argument_id": "A1",
                "type": "counterargues",
                "explanation": "The second argument counters the first.",
            }
        ],
    }


def test_evaluate_saved_report_returns_all_metrics_and_diagnostics(tmp_path):
    golden_path = _write_json(
        tmp_path / "argument-annotations.json", _golden_annotation()
    )
    report_path = _write_json(tmp_path / "report.json", _saved_report())

    result = _evaluate_saved_report(
        report_path, golden_path, match_mode="fuzzy"
    )

    assert result["benchmark_status"] == "evaluated"
    assert result["benchmark_match_mode"] == "fuzzy"
    assert result["golden_dataset_version"] == "test-1.0.0"

    for name in QUALITY_METRIC_NAMES:
        assert name in result
        assert 0.0 <= result[name] <= 1.0

    for name in DIAGNOSTIC_NAMES:
        assert name in result
        assert isinstance(result[name], int)
        assert result[name] >= 0

    assert result["predicted_arguments"] == 2
    assert result["golden_arguments"] == 2
    assert result["matched_arguments"] == 2
    assert result["predicted_pairs"] == 1
    assert result["golden_pairs"] == 1
    assert result["matched_pairs"] == 1
    assert result["argument_level_f1"] == 1.0
    assert result["pair_level_f1"] == 1.0


def test_evaluate_saved_report_missing_golden_dataset_does_not_raise(tmp_path):
    report_path = _write_json(tmp_path / "report.json", _saved_report())
    missing_golden = tmp_path / "does-not-exist.json"

    result = _evaluate_saved_report(report_path, missing_golden, "fuzzy")

    assert result["benchmark_status"] == "golden_dataset_unavailable"
    assert "benchmark_error" in result
    for name in QUALITY_METRIC_NAMES:
        assert name not in result


def test_evaluate_saved_report_missing_report_does_not_raise(tmp_path):
    golden_path = _write_json(
        tmp_path / "argument-annotations.json", _golden_annotation()
    )

    result = _evaluate_saved_report(
        tmp_path / "missing-report.json", golden_path, "fuzzy"
    )

    assert result["benchmark_status"] == "report_unavailable"
