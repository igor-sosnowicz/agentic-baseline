"""Unit tests for the experiments Pydantic schemas.

Pure logic tests — no API keys, no document setup, no LLM calls.
"""

import pytest
from pydantic import ValidationError

from agentic_baseline.experiments.schemas import (
    EnvironmentFingerprint,
    MetricSummary,
    RunRecord,
    SuiteComparison,
    SuiteResult,
    VariantResult,
    VariantSpec,
    VariantSummary,
)


def _make_run_record(**overrides) -> RunRecord:
    data = dict(
        variant="general-baseline",
        run_index=0,
        seed=42,
        run_id="run-0001",
        trace_id="trace-0001",
        output_dir="/tmp/experiments/exp-1/general-baseline/run-0001",
        config_hash="a" * 64,
        status="ok",
        metrics={"model_calls": 3, "total_cost_usd": 0.0012},
    )
    data.update(overrides)
    return RunRecord(**data)


def _make_variant_summary(**overrides) -> VariantSummary:
    data = dict(
        variant="general-baseline",
        config_hash="a" * 64,
        experiment_name="experiment-1",
        succeeded=2,
        failed=1,
        num_runs=3,
        metrics={"model_calls": MetricSummary(count=2, mean=4.0)},
        success_rate=2 / 3,
        failure_rate=1 / 3,
    )
    data.update(overrides)
    return VariantSummary(**data)


# --- MetricSummary ---


def test_metric_summary_all_fields():
    summary = MetricSummary(count=3, mean=4.0, std=1.0, min=3.0, max=5.0)
    assert summary.count == 3
    assert summary.mean == 4.0
    assert summary.std == 1.0
    assert summary.min == 3.0
    assert summary.max == 5.0


def test_metric_summary_count_only():
    summary = MetricSummary(count=0)
    assert summary.count == 0
    assert summary.mean is None
    assert summary.std is None
    assert summary.min is None
    assert summary.max is None


# --- VariantSummary ---


def test_variant_summary_valid():
    summary = _make_variant_summary()
    assert summary.variant == "general-baseline"
    assert summary.num_runs == 3
    assert summary.success_rate == pytest.approx(2 / 3)
    assert summary.failure_rate == pytest.approx(1 / 3)
    assert summary.metrics["model_calls"].mean == 4.0


# --- SuiteComparison ---


def test_suite_comparison_valid():
    comparison = SuiteComparison(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variants={"general-baseline": _make_variant_summary()},
        rankings={"by_cost": ["general-baseline"], "by_duration": ["general-baseline"]},
    )
    assert comparison.task == "question_answering"
    assert comparison.instance_id == "inst-001"
    assert comparison.base_seed == 7
    assert comparison.rankings["by_cost"] == ["general-baseline"]


def test_suite_comparison_base_seed_optional():
    comparison = SuiteComparison(
        task="task",
        instance_id="inst",
        num_runs=1,
        variants={},
        rankings={"by_cost": [], "by_duration": []},
    )
    assert comparison.base_seed is None


# --- EnvironmentFingerprint ---


def test_environment_fingerprint_valid():
    fingerprint = EnvironmentFingerprint(
        python_version="3.13.14",
        platform="Linux-6.x-x86_64",
        package_versions={"pydantic": "2.9.0", "pytest": "9.2.0"},
        numpy_present=True,
    )
    assert fingerprint.python_version == "3.13.14"
    assert fingerprint.platform == "Linux-6.x-x86_64"
    assert fingerprint.package_versions["pydantic"] == "2.9.0"
    assert fingerprint.numpy_present is True


def test_environment_fingerprint_numpy_absent():
    fingerprint = EnvironmentFingerprint(
        python_version="3.13",
        platform="Linux",
        package_versions={},
        numpy_present=False,
    )
    assert fingerprint.numpy_present is False


# --- RunRecord ---


def test_run_record_valid():
    record = _make_run_record()
    assert record.variant == "general-baseline"
    assert record.run_index == 0
    assert record.seed == 42
    assert record.status == "ok"
    assert record.error is None
    assert record.error_type is None


def test_run_record_with_error():
    record = _make_run_record(
        status="error",
        error_type="RateLimitError",
        error="rate limit exceeded",
        metrics={},
    )
    assert record.status == "error"
    assert record.error_type == "RateLimitError"
    assert record.error == "rate limit exceeded"


def test_run_record_rejects_invalid_status():
    with pytest.raises(ValidationError):
        _make_run_record(status="pending")


def test_run_record_rejects_wrong_case_status():
    with pytest.raises(ValidationError):
        _make_run_record(status="OK")


def test_run_record_missing_required_field():
    with pytest.raises(ValidationError):
        RunRecord(variant="general-baseline")


# --- VariantResult ---


def test_variant_result_valid():
    result = VariantResult(
        variant="general-baseline",
        config_hash="a" * 64,
        experiment_name="experiment-1",
        runs=[_make_run_record(), _make_run_record(run_index=1)],
        succeeded=2,
        failed=0,
    )
    assert result.variant == "general-baseline"
    assert len(result.runs) == 2
    assert result.succeeded == 2
    assert result.failed == 0


# --- SuiteResult ---


def test_suite_result_valid():
    suite = SuiteResult(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variants=[
            VariantResult(
                variant="general-baseline",
                config_hash="a" * 64,
                experiment_name="experiment-1",
                runs=[_make_run_record()],
                succeeded=1,
                failed=0,
            )
        ],
        suite_dir="/tmp/experiments/exp-1",
    )
    assert suite.task == "question_answering"
    assert suite.instance_id == "inst-001"
    assert suite.base_seed == 7
    assert len(suite.variants) == 1
    assert suite.comparison is None


def test_suite_result_with_comparison():
    comparison = SuiteComparison(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variants={},
        rankings={"by_cost": [], "by_duration": []},
    )
    suite = SuiteResult(
        task="question_answering",
        instance_id="inst-001",
        base_seed=7,
        num_runs=3,
        variants=[],
        suite_dir="/tmp/experiments/exp-1",
        comparison=comparison,
    )
    assert suite.comparison is not None
    assert suite.comparison.task == "question_answering"


# --- VariantSpec ---


def test_variant_spec_valid_all_names():
    for name in (
        "general-baseline",
        "general-high-level",
        "general-low-level",
        "specific-baseline",
        "specific-high-level",
        "specific-low-level",
    ):
        spec = VariantSpec(
            name=name,
            description="test description",
            task_framing="task" if name.startswith("specific") else "general",
            decomposition="none",
            agent_configs=["general_purpose"],
        )
        assert spec.name == name
        assert spec.subagents == {}


def test_variant_spec_valid_high_and_low_decomposition():
    spec = VariantSpec(
        name="specific-high-level",
        description="test description",
        task_framing="task",
        decomposition="high",
        agent_configs=["researcher"],
        experiment_name="experiment-1",
        subagents={"researcher": ["document_search"]},
    )
    assert spec.decomposition.value == "high"
    assert spec.subagents == {"researcher": ["document_search"]}


def test_variant_spec_defaults():
    spec = VariantSpec(
        name="general-baseline",
        description="test description",
        task_framing="general",
        decomposition="none",
        agent_configs=["general_purpose"],
    )
    assert spec.experiment_name is None
    assert spec.subagents == {}


def test_variant_spec_rejects_invalid_name():
    with pytest.raises(ValidationError):
        VariantSpec(
            name="bogus_variant",
            description="test description",
            task_framing="general",
            decomposition="none",
            agent_configs=["general_purpose"],
        )


def test_variant_spec_rejects_invalid_task_framing():
    with pytest.raises(ValidationError):
        VariantSpec(
            name="general-baseline",
            description="test description",
            task_framing="weird",
            decomposition="none",
            agent_configs=["general_purpose"],
        )


def test_variant_spec_rejects_invalid_decomposition():
    with pytest.raises(ValidationError):
        VariantSpec(
            name="general-baseline",
            description="test description",
            task_framing="general",
            decomposition="extreme",
            agent_configs=["general_purpose"],
        )
