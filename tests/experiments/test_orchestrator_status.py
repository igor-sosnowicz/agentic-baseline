"""Offline status-semantics tests for the experiment orchestrator.

Covers the report gate (B1 / M5), node-error propagation (M3), and failed-run
metadata preservation (M2). No API calls are made: agents and graphs are mocked
and all artifacts are written under ``tmp_path``.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.config.schemas import DecompositionLevel
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.experiments.orchestrator import (
    _node_error_policy,
    run_decomposition_workflow,
    run_experiment_variant,
)


def _agent_config(tmp_path: Path) -> AgentConfig:
    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("system prompt", encoding="utf-8")
    return AgentConfig(
        name="task-specific",
        model="gemini-2.5-flash",
        model_provider="google",
        reasoning_effort="medium",
        tools=[],
        system_prompt_path=prompt_file,
        agent_state=GeneralAgentState,
    )


def _write_report(path: Path, *, arguments: list | None = None) -> Path:
    path.write_text(
        json.dumps(
            {
                "title": "Report",
                "summary": "Summary",
                "arguments": arguments if arguments is not None else [{"id": "A1"}],
                "relations": [],
            }
        ),
        encoding="utf-8",
    )
    return path


def _run_workflow(
    tmp_path: Path,
    *,
    variant: str,
    decomposition: DecompositionLevel,
    saved_report: dict | None,
    final_state: dict | None = None,
    graph_exception: Exception | None = None,
    benchmark_data: dict | None = None,
):
    context = SimpleNamespace(
        output_dir=tmp_path,
        run_id="run-1",
        trace_id="trace-1",
        experiment_id=variant,
        instance_id="instance-1",
    )
    experiment = SimpleNamespace(
        decomposition=decomposition,
        model_dump=dict,
    )

    agent = MagicMock()
    agent.ainvoke = AsyncMock(return_value={"messages": [], "report_answer": "answer"})

    graph = MagicMock()
    if graph_exception is not None:
        graph.ainvoke = AsyncMock(side_effect=graph_exception)
    else:
        graph.ainvoke = AsyncMock(return_value=final_state or {})

    with ExitStack() as stack:
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.get_experiment",
                return_value=experiment,
            )
        )
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.setup_reproducibility")
        )
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.RunContext")
        ).create.return_value = context
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.EventLogger")
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.enforce_temperature_zero",
                new_callable=AsyncMock,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.load_agent_config",
                return_value=_agent_config(tmp_path),
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.compute_config_hash",
                return_value="hash",
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.build_agent",
                new_callable=AsyncMock,
                return_value=agent,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.build_high_level_workflow",
                return_value=graph,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.build_low_level_workflow",
                return_value=graph,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator._extract_saved_report",
                return_value=saved_report,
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
                "agentic_baseline.experiments.orchestrator."
                "write_reproducibility_artifacts"
            )
        )
        if benchmark_data is not None:
            stack.enter_context(
                patch(
                    "agentic_baseline.experiments.orchestrator."
                    "_evaluate_saved_report",
                    return_value=benchmark_data,
                )
            )

        return asyncio.run(
            run_decomposition_workflow(
                task="Does God exist?",
                variant=variant,
                run_index=0,
                seed=1,
                base_seed=1,
            )
        )


# --- B1: NONE branch without a persisted report ---


def test_none_variant_without_report_is_error(tmp_path: Path) -> None:
    record = _run_workflow(
        tmp_path,
        variant="specific-baseline",
        decomposition=DecompositionLevel.NONE,
        saved_report=None,
    )

    assert record.status == "error"
    assert record.error_type == "MissingReport"
    assert "persisted report" in (record.error or "")
    assert record.metrics["status"] == "error"
    assert record.metrics["error_type"] == "MissingReport"


def test_none_variant_without_report_not_counted_as_succeeded(
    tmp_path: Path,
) -> None:
    """The variant runner must not count a reportless NONE run as success."""
    context = SimpleNamespace(
        output_dir=tmp_path / "run",
        run_id="run-1",
        trace_id="trace-1",
        experiment_id="specific-baseline",
        instance_id="instance-1",
    )
    experiment = SimpleNamespace(
        decomposition=DecompositionLevel.NONE,
        model_dump=dict,
    )
    agent = MagicMock()
    agent.ainvoke = AsyncMock(return_value={"messages": []})

    with ExitStack() as stack:
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.get_experiment",
                return_value=experiment,
            )
        )
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.setup_reproducibility")
        )
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.RunContext")
        ).create.return_value = context
        stack.enter_context(
            patch("agentic_baseline.experiments.orchestrator.EventLogger")
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.enforce_temperature_zero",
                new_callable=AsyncMock,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.load_agent_config",
                return_value=_agent_config(tmp_path),
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.compute_config_hash",
                return_value="hash",
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.build_agent",
                new_callable=AsyncMock,
                return_value=agent,
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator._extract_saved_report",
                return_value=None,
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
                "agentic_baseline.experiments.orchestrator."
                "write_reproducibility_artifacts"
            )
        )
        stack.enter_context(
            patch(
                "agentic_baseline.experiments.orchestrator.PROJECT_ROOT",
                tmp_path,
            )
        )

        result = asyncio.run(
            run_experiment_variant(
                task="Does God exist?",
                variant="specific-baseline",
                seed=1,
                num_runs=1,
            )
        )

    assert result.succeeded == 0
    assert result.failed == 1
    manifest = json.loads(
        (tmp_path / "data" / "experiments" / "specific-baseline"
         / "runs_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["runs"][0]["status"] == "error"


# --- M5: in-memory report without a persisted file ---


def test_high_level_in_memory_report_without_file_is_error(
    tmp_path: Path,
) -> None:
    record = _run_workflow(
        tmp_path,
        variant="specific-high-level",
        decomposition=DecompositionLevel.HIGH,
        saved_report=None,
        final_state={
            "final_report": {"report_id": "in-memory-report"},
            "report_answer": "answer",
            "errors": [],
        },
    )

    assert record.status == "error"
    assert record.error_type == "MissingReport"


def test_low_level_in_memory_report_without_file_is_error(
    tmp_path: Path,
) -> None:
    record = _run_workflow(
        tmp_path,
        variant="specific-low-level",
        decomposition=DecompositionLevel.LOW,
        saved_report=None,
        final_state={
            "final_report": {"report_id": "in-memory-report"},
            "report_answer": "answer",
            "errors": [],
        },
    )

    assert record.status == "error"
    assert record.error_type == "MissingReport"


# --- M3: intermediate node errors are persisted and fail the run ---


def test_node_error_survives_and_forces_error_status(tmp_path: Path) -> None:
    report = _write_report(tmp_path / "report.json")
    record = _run_workflow(
        tmp_path,
        variant="specific-high-level",
        decomposition=DecompositionLevel.HIGH,
        saved_report={"report_id": "r1", "report_path": str(report)},
        final_state={
            "errors": ["finder failed"],
            "final_report": {"report_id": "r1"},
            "report_answer": "answer",
        },
        benchmark_data={"benchmark_status": "evaluated"},
    )

    assert record.status == "error"
    assert record.error_type == "NodeError"
    assert record.error == "finder failed"
    assert record.metrics["errors"] == ["finder failed"]
    assert record.metrics["status"] == "error"

    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "error"
    assert result["error_type"] == "NodeError"
    assert result["errors"] == ["finder failed"]
    assert result["benchmark_status"] != "evaluated"


def test_node_error_policy_only_fails_on_real_errors() -> None:
    assert _node_error_policy([]) is None
    assert _node_error_policy(["finder failed"]) == ("NodeError", "finder failed")
    assert _node_error_policy(["a", "b"]) == ("NodeError", "a; b")


def test_normal_finaliser_answer_is_not_node_error(tmp_path: Path) -> None:
    """A successful finaliser answer (errors == []) must stay status="ok"."""
    report = _write_report(tmp_path / "report.json")
    answer = "A1: the corpus supports a counterargument between religion and science."

    record = _run_workflow(
        tmp_path,
        variant="specific-high-level",
        decomposition=DecompositionLevel.HIGH,
        saved_report={"report_id": "r1", "report_path": str(report)},
        final_state={
            "errors": [],
            "final_report": {"report_id": "r1"},
            "report_answer": answer,
        },
        benchmark_data={"benchmark_status": "not_evaluated"},
    )

    assert record.status == "ok"
    assert record.error_type is None
    assert record.error is None


# --- M2: failed runs keep their identity and partial metrics ---


def test_failed_run_record_keeps_identity_and_result_file(
    tmp_path: Path,
) -> None:
    record = _run_workflow(
        tmp_path,
        variant="specific-high-level",
        decomposition=DecompositionLevel.HIGH,
        saved_report=None,
        graph_exception=RuntimeError("graph exploded"),
    )

    assert record.status == "error"
    assert record.error_type == "RuntimeError"
    assert record.run_id == "run-1"
    assert record.trace_id == "trace-1"
    assert record.output_dir == str(tmp_path)
    assert record.config_hash == "hash"
    assert record.result_file == str(tmp_path / "result.json")
    assert record.metrics["status"] == "error"
    assert record.metrics["error"] == "graph exploded"

    result_path = Path(record.result_file)
    assert result_path.is_file()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["run_id"] == "run-1"
    assert result["trace_id"] == "trace-1"
    assert result["variant"] == "specific-high-level"
    assert result["status"] == "error"
    assert result["error_type"] == "RuntimeError"
    assert result["error"] == "graph exploded"
    assert result["seed"] == 1

    metrics_path = tmp_path / "metrics.json"
    assert metrics_path.is_file()
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["run_id"] == "run-1"
    assert metrics["status"] == "error"
