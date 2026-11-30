"""Offline tests for suite-level base-seed resolution (M1).

The variant runner is mocked; no API calls are made. Suite artifacts are
written under ``tmp_path``.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from agentic_baseline.experiments.orchestrator import run_experiment_suite
from agentic_baseline.experiments.reproducibility import derive_seed
from agentic_baseline.experiments.schemas import RunRecord, VariantResult


def _fake_variant(**kwargs) -> VariantResult:
    variant = kwargs["variant"]
    base_seed = kwargs["seed"]
    num_runs = kwargs["num_runs"]
    runs = [
        RunRecord(
            variant=variant,
            run_index=index,
            seed=derive_seed(base_seed, index),
            base_seed=base_seed,
            instance_id=kwargs["instance_id"],
            run_id=f"{variant}-run-{index}",
            trace_id=f"{variant}-trace-{index}",
            output_dir=str(Path("/tmp") / variant / f"run_{index}"),
            config_hash="a" * 64,
            status="ok",
            metrics={
                "total_cost_usd": 0.01,
                "benchmark_status": "evaluated",
                "golden_dataset_version": "1.0.0",
            },
            result_file=str(Path("/tmp") / variant / f"run_{index}" / "result.json"),
        )
        for index in range(num_runs)
    ]
    return VariantResult(
        variant=variant,
        config_hash="a" * 64,
        experiment_name="baseline",
        runs=runs,
        succeeded=num_runs,
        failed=0,
    )


def test_suite_resolves_one_base_seed_and_persists_it(tmp_path: Path) -> None:
    captured_seeds: list[int] = []

    async def _side_effect(**kwargs):
        captured_seeds.append(kwargs["seed"])
        return _fake_variant(**kwargs)

    with ExitStack() as stack:
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator."
                "run_experiment_variant",
                new=AsyncMock(side_effect=_side_effect),
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.load_golden_dataset",
                return_value=MagicMock(),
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
                variants=["general-baseline", "specific-baseline"],
                seed=None,
                num_runs=2,
                compare=True,
            )
        )

    assert len(captured_seeds) == 2
    assert captured_seeds[0] == captured_seeds[1]
    base_seed = captured_seeds[0]
    assert base_seed is not None
    assert result.base_seed == base_seed

    all_runs = [run for variant in result.variants for run in variant.runs]
    assert len(all_runs) == 4
    assert {run.base_seed for run in all_runs} == {base_seed}
    for variant in result.variants:
        for run in variant.runs:
            assert run.seed == derive_seed(base_seed, run.run_index)

    assert result.comparison is not None
    assert result.comparison.base_seed == base_seed

    suite_manifest_path = Path(result.suite_dir) / "suite_manifest.json"
    suite_manifest = json.loads(suite_manifest_path.read_text(encoding="utf-8"))
    assert suite_manifest["base_seed"] == base_seed
    assert suite_manifest["base_seed"] is not None
    manifest_run_seeds = [
        run["base_seed"]
        for variant in suite_manifest["variants"]
        for run in variant["runs"]
    ]
    assert manifest_run_seeds
    assert set(manifest_run_seeds) == {base_seed}
