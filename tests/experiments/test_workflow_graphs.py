"""
Tests for workflow graph assembly and output extraction.

The high-level and low-level workflow builders are exercised without making
any model or API calls: :func:`make_agent_node`, :func:`build_agent` and
:func:`wrap_subagent_as_tool` are stubbed, and :func:`load_agent_config` is
stubbed to return a lightweight fake config (real YAML loading is covered by
``test_agent_configs.py``).

The workflow config names mirror ``VARIANT_REGISTRY`` (full agent-config
names) so the tests exercise the real name/role contract.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.graph.state import CompiledStateGraph

from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.workflow.delegation import (
    MAX_GRAPH_STEPS,
    MAX_TOOL_CALLS_PER_NODE,
    RECURSION_LIMIT,
)
from agentic_baseline.workflow.high_level import build_high_level_workflow
from agentic_baseline.workflow.low_level import build_low_level_workflow
from agentic_baseline.workflow.output import extract_and_save_output

WORKFLOW_CONFIGS = [
    "general-purpose-argument-finder",
    "general-purpose-argument-analyst",
    "general-purpose-finaliser",
]

SUBAGENTS_BY_CONFIG = {
    "general-purpose-argument-finder": [
        "general-purpose-claim-finder",
        "general-purpose-evidence-matcher",
        "general-purpose-argument-combiner",
    ],
    "general-purpose-argument-analyst": [
        "general-purpose-stylist",
        "general-purpose-framer",
    ],
    "general-purpose-finaliser": [
        "general-purpose-stylist",
        "general-purpose-deduplicator",
    ],
}

EXPECTED_EDGES = [
    ("__start__", "general-purpose-argument-finder"),
    ("general-purpose-argument-finder", "general-purpose-argument-analyst"),
    ("general-purpose-argument-analyst", "general-purpose-finaliser"),
    ("general-purpose-finaliser", "__end__"),
]

VALID_REPORT = {
    "title": "Test report",
    "summary": "A short summary.",
    "arguments": [
        {
            "id": "A1",
            "claim": "The central claim.",
            "evidence": ["Evidence item."],
            "style": "Political",
            "source_ids": ["aaaaaaaaaaaaaaaa"],
        }
    ],
    "sources": [{"document_id": "aaaaaaaaaaaaaaaa"}],
}

INVALID_REPORTS = [
    {"title": ""},
    {"title": "T", "summary": "S"},
    None,
]


def _fake_agent_config(name: str = "general-purpose-argument-finder") -> AgentConfig:
    return AgentConfig(
        name=name,
        model="gemini-2.5-flash",
        model_provider="google",
        reasoning_effort="medium",
        tools=[],
        system_prompt_path=Path(__file__).with_suffix(".md"),
        agent_state=GeneralAgentState,
    )


def _fake_context() -> SimpleNamespace:
    return SimpleNamespace(run_id="test-run-1")


def _fake_logger() -> SimpleNamespace:
    return SimpleNamespace(log=lambda *args, **kwargs: None)


def _graph_node_names(graph: CompiledStateGraph) -> set[str]:
    return set(graph.get_graph().nodes)


def _graph_edges(graph: CompiledStateGraph) -> list[tuple[str, str]]:
    graph_obj = graph.get_graph()
    return [(edge.source, edge.target) for edge in graph_obj.edges]


def test_build_high_level_workflow_compiles() -> None:
    stub_node = AsyncMock()
    with patch(
        "agentic_baseline.workflow.high_level.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.high_level.make_agent_node",
        new_callable=AsyncMock,
    ) as mock_make_agent_node:
        mock_make_agent_node.return_value = stub_node
        graph = build_high_level_workflow(
            WORKFLOW_CONFIGS, "test-experiment", _fake_context(), _fake_logger()
        )

    assert isinstance(graph, CompiledStateGraph)
    assert _graph_node_names(graph) >= set(WORKFLOW_CONFIGS)
    edges = _graph_edges(graph)
    for edge in EXPECTED_EDGES:
        assert edge in edges, f"expected edge missing: {edge}"
    assert graph.recursion_limit == RECURSION_LIMIT
    assert mock_make_agent_node.call_count == len(WORKFLOW_CONFIGS)
    called_configs = {
        call.kwargs["agent_config_name"]
        for call in mock_make_agent_node.call_args_list
    }
    assert called_configs == set(WORKFLOW_CONFIGS)
    # High-level workflows do not attach subagent tools.
    assert all(
        call.kwargs.get("extra_tools") in (None, [])
        for call in mock_make_agent_node.call_args_list
    )


def test_build_low_level_workflow_compiles_and_wires_subagent_tools() -> None:
    stub_graph = AsyncMock()
    stub_node = AsyncMock()
    with patch(
        "agentic_baseline.workflow.low_level.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.low_level.build_agent",
        new_callable=AsyncMock,
    ) as mock_build_agent, patch(
        "agentic_baseline.workflow.low_level.wrap_subagent_as_tool"
    ) as mock_wrap_subagent, patch(
        "agentic_baseline.workflow.low_level.make_agent_node",
        new_callable=AsyncMock,
    ) as mock_make_agent_node:
        mock_build_agent.return_value = stub_graph
        mock_wrap_subagent.return_value = SimpleNamespace(name="wrapped-subagent")
        mock_make_agent_node.return_value = stub_node
        graph = build_low_level_workflow(
            WORKFLOW_CONFIGS,
            SUBAGENTS_BY_CONFIG,
            "test-experiment",
            _fake_context(),
            _fake_logger(),
        )

    assert isinstance(graph, CompiledStateGraph)
    assert _graph_node_names(graph) >= set(WORKFLOW_CONFIGS)
    edges = _graph_edges(graph)
    for edge in EXPECTED_EDGES:
        assert edge in edges, f"expected edge missing: {edge}"
    assert graph.recursion_limit == RECURSION_LIMIT
    assert graph.max_tool_calls_per_node == MAX_TOOL_CALLS_PER_NODE
    assert graph.max_graph_steps == MAX_GRAPH_STEPS

    # Every declared subagent is built and wrapped as a delegation tool.
    expected_subagents = {
        subagent
        for subagents in SUBAGENTS_BY_CONFIG.values()
        for subagent in subagents
    }
    wrapped_ids = {
        call.kwargs["subagent_id"] for call in mock_wrap_subagent.call_args_list
    }
    assert wrapped_ids == expected_subagents
    assert all(
        call.kwargs["subagent_graph"] is stub_graph
        for call in mock_wrap_subagent.call_args_list
    )

    # Subagents are built through build_agent.
    built_names = {call.args[0].name for call in mock_build_agent.call_args_list}
    assert expected_subagents <= built_names
    assert not (set(WORKFLOW_CONFIGS) & built_names)

    # Top-level nodes are built through make_agent_node and receive the
    # subagent tools wrapped for their role.
    called_configs = {
        call.kwargs["agent_config_name"]: call.kwargs.get("extra_tools") or []
        for call in mock_make_agent_node.call_args_list
    }
    assert set(called_configs) == set(WORKFLOW_CONFIGS)
    for config_name, subagent_names in SUBAGENTS_BY_CONFIG.items():
        tools = called_configs[config_name]
        assert len(tools) == len(subagent_names)


def test_extract_and_save_output_valid_report() -> None:
    context = _fake_context()
    logger = _fake_logger()
    final_state = {
        "final_report": VALID_REPORT,
        "report_answer": "The short answer.",
    }
    storage_result = {"report_id": "rep-1", "file_path": "/tmp/reports/rep-1.json"}

    with patch(
        "agentic_baseline.workflow.output.save_report_tool"
    ) as mock_save_report_tool:
        mock_save_report_tool.invoke.return_value = storage_result
        result = extract_and_save_output(final_state, context, logger)

    assert result["validation_ok"] is True
    assert result["validation_errors"] == []
    assert result["report_id"] == "rep-1"
    assert result["file_path"] == "/tmp/reports/rep-1.json"
    assert result["report_answer"] == "The short answer."
    mock_save_report_tool.invoke.assert_called_once()


@pytest.mark.parametrize(
    "final_report",
    INVALID_REPORTS,
    ids=lambda item: repr(item)[:50],
)
def test_extract_and_save_output_invalid_input_reports_without_raising(
    final_report: object,
) -> None:
    context = _fake_context()
    logger = _fake_logger()
    final_state = {"final_report": final_report, "report_answer": "..."}

    # The function must never raise: validation failures are reported.
    result = extract_and_save_output(final_state, context, logger)

    assert result["validation_ok"] is False
    assert result["validation_errors"]
    assert result["report_id"] is None
    assert result["file_path"] is None
