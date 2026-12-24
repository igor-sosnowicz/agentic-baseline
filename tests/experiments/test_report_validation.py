"""Offline tests for empty-report validation in the experiment orchestrator.

Covers :func:`_validate_report_content` and the status transition that turns a
zero-argument / zero-relation saved report into an ``EmptyReport`` error. No API
calls are made.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.config.schemas import DecompositionLevel
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.experiments.orchestrator import (
    _validate_report_content,
    run_decomposition_workflow,
)
from agentic_baseline.workflow.delegation import RECURSION_LIMIT


def _write_report(path: Path, *, arguments: list, relations: list) -> Path:
    path.write_text(
        json.dumps({"arguments": arguments, "relations": relations}),
        encoding="utf-8",
    )
    return path


def test_empty_arguments_report_is_rejected(tmp_path: Path) -> None:
    report = _write_report(
        tmp_path / "report.json",
        arguments=[],
        relations=[{"a": 1, "b": 2}],
    )
    assert _validate_report_content(report) == (
        False,
        "Report contains no arguments.",
    )


def test_arguments_without_relations_are_valid(tmp_path: Path) -> None:
    """Zero relations is valid: "empty" means zero arguments (decision)."""
    report = _write_report(
        tmp_path / "report.json",
        arguments=[{"id": 1}],
        relations=[],
    )
    assert _validate_report_content(report) == (True, None)


def test_benchmark_validity_policy_arguments_rule(tmp_path: Path) -> None:
    """Arguments + zero relations is valid; zero arguments is invalid."""
    with_arguments = _write_report(
        tmp_path / "with_arguments.json",
        arguments=[{"id": "A1"}],
        relations=[],
    )
    without_arguments = _write_report(
        tmp_path / "without_arguments.json",
        arguments=[],
        relations=[],
    )

    assert _validate_report_content(with_arguments) == (True, None)
    valid, reason = _validate_report_content(without_arguments)
    assert valid is False
    assert reason == "Report contains no arguments."


def test_valid_report_passes(tmp_path: Path) -> None:
    report = _write_report(
        tmp_path / "report.json",
        arguments=[{"id": 1}],
        relations=[{"a": 1, "b": 2}],
    )
    assert _validate_report_content(report) == (True, None)


def test_missing_and_unreadable_report_is_rejected(tmp_path: Path) -> None:
    assert _validate_report_content(tmp_path / "absent.json") == (
        False,
        "Report file is missing or unreadable.",
    )
    broken = tmp_path / "broken.json"
    broken.write_text("not json", encoding="utf-8")
    assert _validate_report_content(broken) == (
        False,
        "Report file is missing or unreadable.",
    )
    assert _validate_report_content(None) == (
        False,
        "Report file is missing or unreadable.",
    )


def test_recursion_limit_raised_and_literal_removed() -> None:
    assert RECURSION_LIMIT >= 60

    src_root = Path(__file__).resolve().parents[2] / "src"
    offenders = []
    for path in src_root.rglob("*.py"):
        if '"recursion_limit": 25' in path.read_text(encoding="utf-8"):
            offenders.append(str(path))
    assert offenders == []


def test_run_with_empty_saved_report_is_recorded_as_error(
    tmp_path: Path,
) -> None:
    """A saved report with zero arguments must not be recorded as ``ok``."""
    report = _write_report(
        tmp_path / "report.json",
        arguments=[],
        relations=[],
    )
    context = SimpleNamespace(
        output_dir=tmp_path,
        run_id="run-1",
        trace_id="trace-1",
        experiment_id="specific-baseline",
        instance_id="instance-1",
    )
    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("system prompt", encoding="utf-8")
    agent_config = AgentConfig(
        name="task-specific",
        model="gemini-2.5-flash",
        model_provider="google",
        reasoning_effort="medium",
        tools=[],
        system_prompt_path=prompt_file,
        agent_state=GeneralAgentState,
    )
    experiment = SimpleNamespace(
        decomposition=DecompositionLevel.NONE,
        model_dump=dict,
    )

    with patch(
        "agentic_baseline.experiments.orchestrator.get_experiment",
        return_value=experiment,
    ), patch(
        "agentic_baseline.experiments.orchestrator.setup_reproducibility"
    ), patch(
        "agentic_baseline.experiments.orchestrator.RunContext"
    ) as mock_context, patch(
        "agentic_baseline.experiments.orchestrator.EventLogger"
    ), patch(
        "agentic_baseline.experiments.orchestrator.enforce_temperature_zero",
        new_callable=AsyncMock,
    ), patch(
        "agentic_baseline.experiments.orchestrator.load_agent_config",
        return_value=agent_config,
    ), patch(
        "agentic_baseline.experiments.orchestrator.compute_config_hash",
        return_value="hash",
    ), patch(
        "agentic_baseline.experiments.orchestrator.build_agent",
        new_callable=AsyncMock,
    ) as mock_build_agent, patch(
        "agentic_baseline.experiments.orchestrator._extract_saved_report",
        return_value={
            "report_id": "report-id",
            "report_path": str(report),
        },
    ), patch(
        "agentic_baseline.experiments.orchestrator.save_json"
    ), patch(
        "agentic_baseline.experiments.orchestrator."
        "capture_environment_fingerprint",
        return_value={},
    ), patch(
        "agentic_baseline.experiments.orchestrator."
        "write_reproducibility_artifacts"
    ):
        mock_context.create.return_value = context
        mock_build_agent.return_value.ainvoke = AsyncMock(
            return_value={"messages": []}
        )

        record = asyncio.run(
            run_decomposition_workflow(
                task="Does God exist?",
                variant="specific-baseline",
                run_index=0,
                seed=1,
            )
        )

    assert record.status == "error"
    assert record.error_type == "EmptyReport"
    assert record.error == "Report contains no arguments."
    assert record.metrics["status"] == "error"
    assert record.metrics["error_type"] == "EmptyReport"
