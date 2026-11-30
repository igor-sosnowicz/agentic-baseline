"""Offline tests for the Contradictor benchmark evaluation module."""

import json
from pathlib import Path

import pytest

from agentic_baseline.evaluation import (
    GoldenDataset,
    MetricMatchMode,
    evaluate_report,
    evaluation_provenance,
    load_golden_dataset,
    metrics_as_flat_dict,
)

METRIC_FIELDS = [
    "IoU_for_argument_extraction",
    "argument_level_precision",
    "argument_level_recall",
    "argument_level_f1",
    "pair_level_precision",
    "pair_level_recall",
    "pair_level_f1",
]


def _argument(argument_id: int, claim: str, evidences: list[str]) -> dict:
    return {
        "id": argument_id,
        "claim": {"text": claim},
        "evidence": [{"text": evidence} for evidence in evidences],
    }


def _golden(
    arguments: list[dict],
    relations: list[dict] | None = None,
    version: str = "test-v1",
) -> GoldenDataset:
    return GoldenDataset.from_annotation_dict(
        {
            "version": version,
            "arguments": arguments,
            "relations": relations or [],
        }
    )


def _report(
    arguments: list[dict],
    relations: list[dict] | None = None,
) -> dict:
    return {
        "title": "Test report",
        "summary": "A report used by offline evaluation tests.",
        "arguments": arguments,
        "relations": relations or [],
    }


def _predicted_argument(
    argument_id: str, claim: str, evidences: list[str]
) -> dict:
    return {"id": argument_id, "claim": claim, "evidence": evidences}


def _relation(
    source: str, target: str, relation_type: str = "counterargues"
) -> dict:
    return {
        "source_argument_id": source,
        "target_argument_id": target,
        "type": relation_type,
    }


def _three_argument_golden() -> GoldenDataset:
    return _golden(
        arguments=[
            _argument(1, "Claim one", ["Evidence one"]),
            _argument(2, "Claim two", ["Evidence two"]),
            _argument(3, "Claim three", ["Evidence three"]),
        ],
        relations=[{"a": 1, "b": 2}, {"a": 2, "b": 3}],
    )


def test_perfect_prediction_scores_one() -> None:
    golden = _three_argument_golden()
    report = _report(
        arguments=[
            _predicted_argument("A1", "Claim one", ["Evidence one"]),
            _predicted_argument("A2", "Claim two", ["Evidence two"]),
            _predicted_argument("A3", "Claim three", ["Evidence three"]),
        ],
        relations=[
            _relation("A1", "A2"),
            _relation("A2", "A3", "contradicts"),
        ],
    )

    evaluation = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )

    for value in evaluation.metrics.model_dump().values():
        assert value == pytest.approx(1.0)

    assert evaluation.diagnostics.predicted_arguments == 3
    assert evaluation.diagnostics.golden_arguments == 3
    assert evaluation.diagnostics.matched_arguments == 3
    assert evaluation.diagnostics.predicted_pairs == 2
    assert evaluation.diagnostics.golden_pairs == 2
    assert evaluation.diagnostics.matched_pairs == 2


def test_empty_report_scores_zero() -> None:
    golden = _three_argument_golden()
    evaluation = evaluate_report(
        _report([]), golden, match_mode=MetricMatchMode.EXACT
    )

    for value in evaluation.metrics.model_dump().values():
        assert value == pytest.approx(0.0)

    assert evaluation.diagnostics.predicted_arguments == 0
    assert evaluation.diagnostics.matched_arguments == 0
    assert evaluation.diagnostics.predicted_pairs == 0
    assert evaluation.diagnostics.matched_pairs == 0
    assert evaluation.diagnostics.golden_arguments == 3
    assert evaluation.diagnostics.golden_pairs == 2


def test_partial_prediction_hand_computed_metrics() -> None:
    golden = _golden(
        arguments=[
            _argument(1, "Claim one", ["Evidence one"]),
            _argument(2, "Claim two", ["Evidence two"]),
            _argument(3, "Claim three", ["Evidence three"]),
        ],
        relations=[{"a": 1, "b": 2}, {"a": 1, "b": 3}],
    )
    report = _report(
        arguments=[
            _predicted_argument("A1", "Claim one", ["Evidence one"]),
            _predicted_argument("A2", "Claim two", ["Evidence two"]),
            _predicted_argument("A4", "Claim four", ["Evidence four"]),
        ],
        relations=[
            _relation("A1", "A2"),
            _relation("A2", "A4"),
        ],
    )

    evaluation = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )
    metrics = evaluation.metrics

    # Arguments: predicted {A, B, D}, golden {A, B, C}, matched {A, B}.
    assert metrics.argument_level_precision == pytest.approx(2 / 3)
    assert metrics.argument_level_recall == pytest.approx(2 / 3)
    assert metrics.argument_level_f1 == pytest.approx(2 / 3)
    assert metrics.IoU_for_argument_extraction == pytest.approx(2 / 4)

    # Pairs: predicted {(A, B), (B, D)}, golden {(A, B), (A, C)}.
    assert metrics.pair_level_precision == pytest.approx(1 / 2)
    assert metrics.pair_level_recall == pytest.approx(1 / 2)
    assert metrics.pair_level_f1 == pytest.approx(1 / 2)

    assert evaluation.diagnostics.predicted_arguments == 3
    assert evaluation.diagnostics.golden_arguments == 3
    assert evaluation.diagnostics.matched_arguments == 2
    assert evaluation.diagnostics.predicted_pairs == 2
    assert evaluation.diagnostics.golden_pairs == 2
    assert evaluation.diagnostics.matched_pairs == 1


def test_pair_matching_is_undirected() -> None:
    golden = _golden(
        arguments=[
            _argument(1, "Claim one", ["Evidence one"]),
            _argument(2, "Claim two", ["Evidence two"]),
        ],
        relations=[{"a": 1, "b": 2}],
    )
    report = _report(
        arguments=[
            _predicted_argument("A1", "Claim one", ["Evidence one"]),
            _predicted_argument("A2", "Claim two", ["Evidence two"]),
        ],
        # Reversed relative to the golden relation.
        relations=[_relation("A2", "A1")],
    )

    evaluation = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )

    assert evaluation.metrics.pair_level_precision == pytest.approx(1.0)
    assert evaluation.metrics.pair_level_recall == pytest.approx(1.0)
    assert evaluation.metrics.pair_level_f1 == pytest.approx(1.0)
    assert evaluation.diagnostics.matched_pairs == 1


def test_fuzzy_accepts_paraphrase_that_exact_rejects() -> None:
    golden = _golden(
        arguments=[
            _argument(
                1,
                "The policy reduces carbon emissions",
                [
                    (
                        "A study found emissions fell by 20 percent after the "
                        "policy was introduced."
                    )
                ],
            )
        ]
    )
    report = _report(
        arguments=[
            _predicted_argument(
                "A1",
                "In short, the policy reduces carbon emissions",
                [
                    (
                        "A study found emissions fell by 20 percent after the "
                        "policy was introduced."
                    )
                ],
            )
        ]
    )

    fuzzy = evaluate_report(
        report, golden, match_mode=MetricMatchMode.FUZZY
    )
    exact = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )

    assert fuzzy.metrics.argument_level_recall == pytest.approx(1.0)
    assert fuzzy.diagnostics.matched_arguments == 1
    assert exact.metrics.argument_level_recall == pytest.approx(0.0)
    assert exact.diagnostics.matched_arguments == 0


def test_argument_with_multiple_evidence_expands_to_rows() -> None:
    golden = _golden(
        arguments=[
            _argument(
                1,
                "A claim",
                ["First evidence string", "Second evidence string"],
            )
        ]
    )
    report = _report(
        arguments=[
            _predicted_argument(
                "A1",
                "A claim",
                ["First evidence string", "Second evidence string"],
            )
        ]
    )

    evaluation = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )

    assert evaluation.diagnostics.predicted_arguments == 2
    assert evaluation.diagnostics.golden_arguments == 2
    assert evaluation.diagnostics.matched_arguments == 2
    assert evaluation.metrics.argument_level_recall == pytest.approx(1.0)


def test_non_counter_relation_types_are_excluded_from_pairs() -> None:
    golden = _golden(
        arguments=[
            _argument(1, "Claim one", ["Evidence one"]),
            _argument(2, "Claim two", ["Evidence two"]),
        ],
        relations=[{"a": 1, "b": 2}],
    )
    report = _report(
        arguments=[
            _predicted_argument("A1", "Claim one", ["Evidence one"]),
            _predicted_argument("A2", "Claim two", ["Evidence two"]),
        ],
        relations=[_relation("A1", "A2", "supports")],
    )

    evaluation = evaluate_report(
        report, golden, match_mode=MetricMatchMode.EXACT
    )

    assert evaluation.diagnostics.predicted_pairs == 0
    assert evaluation.diagnostics.matched_pairs == 0
    assert evaluation.metrics.pair_level_precision == pytest.approx(0.0)
    assert evaluation.metrics.pair_level_recall == pytest.approx(0.0)


def test_metrics_flat_dict_and_provenance() -> None:
    golden = _three_argument_golden()
    evaluation = evaluate_report(
        _report([]), golden, match_mode=MetricMatchMode.NORMALIZED
    )

    flat = metrics_as_flat_dict(evaluation)
    assert set(flat) == set(METRIC_FIELDS)
    assert all(isinstance(value, float) for value in flat.values())

    assert evaluation_provenance(evaluation) == {
        "benchmark_match_mode": "normalized",
        "golden_dataset_version": "test-v1",
    }


def _write_annotation(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_loader_loads_valid_annotation_file(tmp_path: Path) -> None:
    annotation = {
        "version": "fixture-v1",
        "arguments": [
            _argument(1, "Claim one", ["Evidence one", "Evidence two"]),
            _argument(2, "Claim two", ["Evidence three"]),
        ],
        "relations": [{"a": 1, "b": 2}],
    }
    path = _write_annotation(
        tmp_path / "argument-annotations.json", annotation
    )

    dataset = load_golden_dataset(path)

    assert dataset.version == "fixture-v1"
    assert len(dataset.arguments) == 3
    assert len(dataset.pairs) == 2


def test_loader_rejects_missing_version(tmp_path: Path) -> None:
    annotation = {
        "arguments": [_argument(1, "Claim one", ["Evidence one"])],
        "relations": [],
    }
    path = _write_annotation(tmp_path / "annotations.json", annotation)

    with pytest.raises(ValueError, match="version"):
        load_golden_dataset(path)


def test_loader_rejects_unknown_relation_id(tmp_path: Path) -> None:
    annotation = {
        "version": "fixture-v1",
        "arguments": [_argument(1, "Claim one", ["Evidence one"])],
        "relations": [{"a": 1, "b": 99}],
    }
    path = _write_annotation(tmp_path / "annotations.json", annotation)

    with pytest.raises(ValueError, match="unknown argument id"):
        load_golden_dataset(path)


def test_loader_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_golden_dataset(tmp_path / "does-not-exist.json")
