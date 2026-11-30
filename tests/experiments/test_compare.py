"""Unit tests for the experiments comparison module.

Pure logic tests — no API keys, no document setup, no LLM calls.
"""

import json
from pathlib import Path

import pytest

from agentic_baseline.experiments.compare import (
    METRIC_NAMES,
    SMALL_SAMPLE_CAVEAT,
    aggregate_variant_metrics,
    build_suite_comparison,
    format_comparison_markdown,
    write_comparison_report,
)
from agentic_baseline.experiments.schemas import (
    RunRecord,
    SuiteComparison,
    VariantResult,
)


def _run_record(
    variant: str,
    run_index: int,
    status: str = "ok",
    metrics: dict | None = None,
) -> RunRecord:
    return RunRecord(
        variant=variant,
        run_index=run_index,
        seed=42 + run_index,
        run_id=f"{variant}-run-{run_index}",
        trace_id=f"{variant}-trace-{run_index}",
        output_dir=f"/tmp/out/{variant}/{run_index}",
        config_hash="a" * 64,
        status=status,
        metrics=metrics or {},
    )


def _variant_result(
    variant: str,
    runs: list[RunRecord],
    *,
    succeeded: int | None = None,
    failed: int | None = None,
) -> VariantResult:
    return VariantResult(
        variant=variant,
        config_hash="a" * 64,
        experiment_name="experiment-1",
        runs=runs,
        succeeded=succeeded if succeeded is not None else sum(
            1 for run in runs if run.status == "ok"
        ),
        failed=failed if failed is not None else sum(
            1 for run in runs if run.status == "error"
        ),
    )


# --- aggregate_variant_metrics ---


def test_aggregate_variant_metrics_all_successful():
    runs = [
        _run_record(
            "v1", 0, "ok", {"model_calls": 3, "total_cost_usd": 0.01, "total_duration_ms": 100.0}
        ),
        _run_record(
            "v1", 1, "ok", {"model_calls": 5, "total_cost_usd": 0.02, "total_duration_ms": 200.0}
        ),
    ]
    summary = aggregate_variant_metrics(runs)
    assert summary.variant == "v1"
    assert summary.succeeded == 2
    assert summary.failed == 0
    assert summary.num_runs == 2
    assert summary.success_rate == 1.0
    assert summary.failure_rate == 0.0

    model_calls = summary.metrics["model_calls"]
    assert model_calls.count == 2
    assert model_calls.mean == 4.0
    assert model_calls.min == 3.0
    assert model_calls.max == 5.0


def test_aggregate_variant_metrics_mix_ok_and_error():
    runs = [
        _run_record("v1", 0, "ok", {"model_calls": 3}),
        _run_record("v1", 1, "error"),
        _run_record("v1", 2, "ok", {"model_calls": 9}),
    ]
    summary = aggregate_variant_metrics(runs)
    assert summary.succeeded == 2
    assert summary.failed == 1
    assert summary.failure_rate == pytest.approx(1 / 3)
    # Failed runs are excluded from the statistics.
    assert summary.metrics["model_calls"].count == 2
    assert summary.metrics["model_calls"].mean == 6.0


def test_aggregate_variant_metrics_missing_metrics_are_skipped():
    runs = [
        _run_record("v1", 0, "ok", {}),
        _run_record("v1", 1, "ok", {"model_calls": 4}),
    ]
    summary = aggregate_variant_metrics(runs)
    assert summary.metrics["model_calls"].count == 1
    # No run reported this metric at all.
    assert summary.metrics["total_cost_usd"].count == 0
    assert summary.metrics["total_cost_usd"].mean is None
    assert summary.metrics["total_cost_usd"].std is None


def test_aggregate_variant_metrics_non_numeric_values_are_skipped():
    runs = [_run_record("v1", 0, "ok", {"model_calls": "many"})]
    summary = aggregate_variant_metrics(runs)
    assert summary.metrics["model_calls"].count == 0


def test_aggregate_variant_metrics_single_run_has_no_std():
    runs = [_run_record("v1", 0, "ok", {"model_calls": 3, "total_cost_usd": 0.01})]
    summary = aggregate_variant_metrics(runs)
    assert summary.metrics["model_calls"].count == 1
    assert summary.metrics["model_calls"].mean == 3.0
    assert summary.metrics["model_calls"].std is None


def test_aggregate_variant_metrics_requires_at_least_one_run():
    with pytest.raises(ValueError, match="at least one run"):
        aggregate_variant_metrics([])


# --- build_suite_comparison ---


def test_build_suite_comparison_rankings_by_cost_and_duration():
    results = [
        _variant_result(
            "cheap",
            [_run_record("cheap", 0, "ok", {"total_cost_usd": 5.0, "total_duration_ms": 200.0})],
        ),
        _variant_result(
            "expensive",
            [_run_record("expensive", 0, "ok", {"total_cost_usd": 1.0, "total_duration_ms": 50.0})],
        ),
    ]
    comparison = build_suite_comparison(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variant_results=results,
    )
    assert comparison.task == "question_answering"
    assert comparison.instance_id == "inst-001"
    assert comparison.base_seed == 7
    assert comparison.num_runs == 3
    assert set(comparison.variants) == {"cheap", "expensive"}
    # Ascending order: cheapest / fastest first.
    assert comparison.rankings["by_cost"] == ["expensive", "cheap"]
    assert comparison.rankings["by_duration"] == ["expensive", "cheap"]


def test_build_suite_comparison_excludes_variants_without_successful_runs():
    results = [
        _variant_result(
            "ok",
            [_run_record("ok", 0, "ok", {"total_cost_usd": 1.0, "total_duration_ms": 10.0})],
        ),
        _variant_result(
            "broken",
            [_run_record("broken", 0, "error")],
            succeeded=0,
            failed=1,
        ),
    ]
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=3,
        variant_results=results,
    )
    assert set(comparison.variants) == {"ok", "broken"}
    assert comparison.rankings["by_cost"] == ["ok"]
    assert comparison.rankings["by_duration"] == ["ok"]


def test_build_suite_comparison_variant_with_no_metrics_not_ranked():
    results = [_variant_result("v1", [_run_record("v1", 0, "ok", {})])]
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=1,
        variant_results=results,
    )
    assert comparison.rankings["by_cost"] == []
    assert comparison.rankings["by_duration"] == []


# --- write_comparison_report ---


def test_write_comparison_report_writes_comparison_json(tmp_path):
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=1,
        num_runs=2,
        variant_results=[
            _variant_result(
                "v1",
                [_run_record("v1", 0, "ok", {"total_cost_usd": 1.0})],
            )
        ],
    )
    path = Path(write_comparison_report(tmp_path, comparison))
    assert path == tmp_path / "comparison.json"
    assert path.is_file()
    markdown_path = tmp_path / "comparison.md"
    assert markdown_path.is_file()
    assert "# Suite Comparison: task" in markdown_path.read_text(encoding="utf-8")

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["task"] == "task"
    assert data["instance_id"] == "inst"
    assert data["base_seed"] == 1
    assert "v1" in data["variants"]
    assert "by_cost" in data["rankings"]
    assert "by_argument_level_f1" in data["rankings"]
    assert "by_pair_level_f1" in data["rankings"]

    # Round-trips back into the schema.
    round_tripped = SuiteComparison.model_validate(data)
    assert round_tripped.task == "task"
    assert round_tripped.variants["v1"].num_runs == 1


# --- format_comparison_markdown ---


def test_format_comparison_markdown_renders_header_and_variant_table():
    comparison = build_suite_comparison(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variant_results=[
            _variant_result(
                "v1",
                [_run_record("v1", 0, "ok", {"model_calls": 3, "total_cost_usd": 0.01})],
            )
        ],
    )
    markdown = format_comparison_markdown(comparison)

    assert "# Suite Comparison: question_answering" in markdown
    assert "- **Instance:** inst-001" in markdown
    assert "- **Base seed:** 7" in markdown
    assert "- **Runs per variant:** 3" in markdown
    assert "### v1" in markdown
    assert "- **Config hash:**" in markdown
    assert "- **Success rate:**" in markdown
    assert "| Metric | Count | Mean | Std | Min | Max |" in markdown
    assert "| model_calls | 1 | 3.0000 | — | 3.0000 | 3.0000 |" in markdown


def test_format_comparison_markdown_renders_rankings_and_caveat():
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=3,
        variant_results=[
            _variant_result(
                "cheap",
                [
                    _run_record(
                        "cheap", 0, "ok", {"total_cost_usd": 1.0, "total_duration_ms": 100.0}
                    )
                ],
            ),
            _variant_result(
                "expensive",
                [
                    _run_record(
                        "expensive", 0, "ok", {"total_cost_usd": 2.0, "total_duration_ms": 50.0}
                    )
                ],
            ),
        ],
    )
    markdown = format_comparison_markdown(comparison)

    assert "## Rankings" in markdown
    assert "### By total cost (ascending)" in markdown
    assert "1. cheap — mean cost $1.0000" in markdown
    assert "2. expensive — mean cost $2.0000" in markdown
    assert "### By total duration (ascending)" in markdown
    assert "1. expensive — mean duration 50.0000 ms" in markdown
    assert "## Caveats" in markdown
    assert SMALL_SAMPLE_CAVEAT in markdown


def test_format_comparison_markdown_no_eligible_variants():
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=1,
        variant_results=[
            _variant_result(
                "broken",
                [_run_record("broken", 0, "error")],
                succeeded=0,
                failed=1,
            )
        ],
    )
    markdown = format_comparison_markdown(comparison)
    assert "## Rankings" in markdown
    assert "_No variant with successful runs._" in markdown


def test_format_comparison_markdown_table_separator_matches_columns():
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=1,
        num_runs=1,
        variant_results=[
            _variant_result(
                "v1",
                [_run_record("v1", 0, "ok", {"model_calls": 1})],
            )
        ],
    )
    markdown = format_comparison_markdown(comparison)

    assert "| Metric | Count | Mean | Std | Min | Max |" in markdown
    assert "|---|---|---|:---:|:---:|:---:|" in markdown
    assert "|---|---|---|:---:|:---:|:---:|:---:|" not in markdown


def test_format_comparison_markdown_distinguishes_missing_benchmark_metrics():
    """Variants succeeded but no quality metrics exist (golden unavailable)."""
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=1,
        num_runs=1,
        variant_results=[
            _variant_result(
                "v1",
                [_run_record("v1", 0, "ok", {"model_calls": 1})],
            )
        ],
    )
    markdown = format_comparison_markdown(comparison)

    assert "_No benchmark metrics available._" in markdown
    assert "_No variant with successful runs._" not in markdown


def test_aggregate_variant_metrics_records_experiment_name():
    runs = [_run_record("v1", 0, "ok", {"model_calls": 1})]
    summary = aggregate_variant_metrics(runs, experiment_name="high_level")
    assert summary.experiment_name == "high_level"


# --- benchmark quality metrics ---


def test_metric_names_include_benchmark_quality_metrics():
    quality = [
        "IoU_for_argument_extraction",
        "argument_level_precision",
        "argument_level_recall",
        "argument_level_f1",
        "pair_level_precision",
        "pair_level_recall",
        "pair_level_f1",
    ]
    assert METRIC_NAMES[-len(quality):] == quality


def test_build_suite_comparison_quality_rankings_are_descending():
    results = [
        _variant_result(
            "low-quality",
            [
                _run_record(
                    "low-quality",
                    0,
                    "ok",
                    {"argument_level_f1": 0.2, "pair_level_f1": 0.1},
                )
            ],
        ),
        _variant_result(
            "high-quality",
            [
                _run_record(
                    "high-quality",
                    0,
                    "ok",
                    {"argument_level_f1": 0.8, "pair_level_f1": 0.9},
                )
            ],
        ),
    ]
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=1,
        variant_results=results,
    )
    assert comparison.rankings["by_argument_level_f1"] == [
        "high-quality",
        "low-quality",
    ]
    assert comparison.rankings["by_pair_level_f1"] == [
        "high-quality",
        "low-quality",
    ]


def test_build_suite_comparison_records_metric_provenance():
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=1,
        variant_results=[
            _variant_result(
                "v1",
                [_run_record("v1", 0, "ok", {"argument_level_f1": 1.0})],
            )
        ],
        metric_match_mode="fuzzy",
        golden_dataset_version="1.0.0",
        golden_dataset_path="/tmp/argument-annotations.json",
    )
    assert comparison.metric_match_mode == "fuzzy"
    assert comparison.golden_dataset_version == "1.0.0"
    assert comparison.golden_dataset_path == "/tmp/argument-annotations.json"


def test_format_comparison_markdown_renders_benchmark_quality_and_diagnostics():
    metrics = {
        "argument_level_f1": 0.75,
        "pair_level_f1": 0.5,
        "predicted_arguments": 4,
        "golden_arguments": 6,
    }
    comparison = build_suite_comparison(
        task="task",
        instance_id="inst",
        base_seed=None,
        num_runs=1,
        variant_results=[
            _variant_result("v1", [_run_record("v1", 0, "ok", metrics)])
        ],
    )
    markdown = format_comparison_markdown(comparison)

    quality_position = markdown.index("**Benchmark quality**")
    operational_position = markdown.index("**Operational metrics**")
    assert quality_position < operational_position
    assert "| argument_level_f1 | 1 | 0.7500 | — | 0.7500 | 0.7500 |" in markdown
    assert "**Benchmark diagnostics (mean counts)**" in markdown
    assert "| predicted_arguments | 4.0000 |" in markdown
    assert "## Rankings by quality" in markdown
    assert "### By argument-level F1 (descending)" in markdown
    assert "### By pair-level F1 (descending)" in markdown
    assert "1. v1 — mean argument-level F1 0.7500" in markdown
    assert SMALL_SAMPLE_CAVEAT in markdown
