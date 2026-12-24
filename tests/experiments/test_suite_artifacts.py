"""Offline end-to-end tests for suite artifacts (m4 / suite reporting)."""

from __future__ import annotations

import asyncio
import json
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agentic_baseline.experiments.orchestrator import run_experiment_suite
from agentic_baseline.experiments.schemas import RunRecord, VariantResult


def _fake_variant(**kwargs) -> VariantResult:
    variant = kwargs["variant"]
    runs = [
        RunRecord(
            variant=variant,
            run_index=index,
            seed=kwargs["seed"] + index,
            base_seed=kwargs["seed"],
            instance_id=kwargs["instance_id"],
            run_id=f"{variant}-run-{index}",
            trace_id=f"{variant}-trace-{index}",
            output_dir=f"/tmp/{variant}/run_{index}",
            config_hash="a" * 64,
            status="ok",
            metrics={
                "total_cost_usd": 0.01,
                "total_duration_ms": 100.0,
                "benchmark_status": "evaluated",
                "argument_level_f1": 0.5,
                "pair_level_f1": 0.5,
                "golden_dataset_version": "1.0.0",
            },
            result_file=f"/tmp/{variant}/run_{index}/result.json",
        )
        for index in range(kwargs["num_runs"])
    ]
    return VariantResult(
        variant=variant,
        config_hash="a" * 64,
        experiment_name="baseline",
        runs=runs,
        succeeded=kwargs["num_runs"],
        failed=0,
    )


def _run_suite(
    tmp_path: Path,
    *,
    compare: bool,
    golden_dataset_path: Path | None = None,
) -> object:
    async def _side_effect(**kwargs):
        return _fake_variant(**kwargs)

    patches = [
        patch(
            "agentic_baseline.experiments.orchestrator.run_experiment_variant",
            new=AsyncMock(side_effect=_side_effect),
        ),
        patch(
            "agentic_baseline.experiments.orchestrator.load_golden_dataset",
            return_value=MagicMock(),
        ),
        patch(
            "agentic_baseline.experiments.orchestrator."
            "capture_environment_fingerprint",
            return_value={},
        ),
        patch(
            "agentic_baseline.experiments.orchestrator.PROJECT_ROOT",
            tmp_path,
        ),
    ]
    with ExitStack() as stack:
        for item in patches:
            stack.enter_context(item)
        return asyncio.run(
            run_experiment_suite(
                task="task",
                variants=["general-baseline", "specific-baseline"],
                seed=7,
                num_runs=1,
                compare=compare,
                golden_dataset_path=golden_dataset_path,
            )
        )


def test_suite_writes_manifest_and_comparison(tmp_path: Path) -> None:
    result = _run_suite(tmp_path, compare=True)
    suite_dir = Path(result.suite_dir)

    assert (suite_dir / "suite_manifest.json").is_file()
    assert (suite_dir / "comparison.json").is_file()
    assert (suite_dir / "comparison.md").is_file()

    manifest = json.loads(
        (suite_dir / "suite_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["base_seed"] == 7
    assert manifest["benchmark_metrics_available"] is True
    assert manifest["evaluated_runs"] == 2
    assert manifest["golden_dataset_available"] is True

    comparison = json.loads(
        (suite_dir / "comparison.json").read_text(encoding="utf-8")
    )
    assert comparison["base_seed"] == 7
    assert set(comparison["variants"]) == {
        "general-baseline",
        "specific-baseline",
    }
    assert comparison["variants"]["general-baseline"]["experiment_name"] == (
        "baseline"
    )


def test_no_compare_omits_comparison_files(tmp_path: Path) -> None:
    result = _run_suite(tmp_path, compare=False)
    suite_dir = Path(result.suite_dir)

    assert (suite_dir / "suite_manifest.json").is_file()
    assert not (suite_dir / "comparison.json").exists()
    assert not (suite_dir / "comparison.md").exists()
    assert result.comparison is None


def test_missing_golden_dataset_is_non_fatal_and_flagged(
    tmp_path: Path,
) -> None:
    missing = tmp_path / "does-not-exist.json"

    with ExitStack() as stack:
        async def _side_effect(**kwargs):
            return _fake_variant(**kwargs)

        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator."
                "run_experiment_variant",
                new=AsyncMock(side_effect=_side_effect),
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator."
                "capture_environment_fingerprint",
                return_value={},
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.PROJECT_ROOT",
                tmp_path,
            )
        )
        result = asyncio.run(
            run_experiment_suite(
                task="task",
                variants=["general-baseline"],
                seed=None,
                num_runs=1,
                compare=True,
                golden_dataset_path=missing,
            )
        )

    suite_dir = Path(result.suite_dir)
    manifest = json.loads(
        (suite_dir / "suite_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["golden_dataset_available"] is False
    assert manifest["golden_dataset_error"]
    assert manifest["benchmark_metrics_available"] is False


@pytest.mark.parametrize("num_runs", [0, -1])
def test_suite_rejects_non_positive_num_runs(num_runs: int) -> None:
    with pytest.raises(ValueError, match="num_runs"):
        asyncio.run(
            run_experiment_suite(
                task="task",
                variants=["general-baseline"],
                seed=1,
                num_runs=num_runs,
            )
        )


def test_suite_rejects_invalid_metric_match_mode() -> None:
    with pytest.raises(ValueError, match="MetricMatchMode"):
        asyncio.run(
            run_experiment_suite(
                task="task",
                variants=["general-baseline"],
                seed=1,
                num_runs=1,
                metric_match_mode="loose",
            )
        )
