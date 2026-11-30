"""Tests for the low-level workflow delegation mandate and first-tool pinning.

No model or API calls are made: agent/subagent construction and the node
factory are stubbed, so only the wiring done by
:func:`build_low_level_workflow` is asserted.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.workflow.low_level import (
    _DELEGATION_MANDATES,
    SUBAGENTS_MAP,
    _delegation_instruction,
    build_low_level_workflow,
)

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

EXPECTED_FIRST_TOOL = {
    "general-purpose-argument-finder": "general-purpose-claim-finder",
    "general-purpose-argument-analyst": "general-purpose-stylist",
    "general-purpose-finaliser": "general-purpose-deduplicator",
}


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


def _fake_wrap(*, subagent_id: str, **_: object) -> SimpleNamespace:
    return SimpleNamespace(name=subagent_id)


def test_low_level_wires_first_tool_and_delegation_instruction() -> None:
    stub_node = AsyncMock()
    with patch(
        "agentic_baseline.workflow.low_level.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.low_level.build_agent",
        new_callable=AsyncMock,
    ), patch(
        "agentic_baseline.workflow.low_level.wrap_subagent_as_tool",
        side_effect=_fake_wrap,
    ), patch(
        "agentic_baseline.workflow.low_level.make_agent_node",
        new_callable=AsyncMock,
    ) as mock_make_agent_node:
        mock_make_agent_node.return_value = stub_node
        build_low_level_workflow(
            WORKFLOW_CONFIGS,
            SUBAGENTS_BY_CONFIG,
            "test-experiment",
            _fake_context(),
            _fake_logger(),
        )

    assert mock_make_agent_node.call_count == len(WORKFLOW_CONFIGS)
    calls = {
        call.kwargs["agent_config_name"]: call.kwargs
        for call in mock_make_agent_node.call_args_list
    }

    for config_name, bound_ids in SUBAGENTS_BY_CONFIG.items():
        kwargs = calls[config_name]
        config = kwargs["agent_config"]
        instruction = kwargs["extra_instruction"]

        assert isinstance(config, AgentConfig)
        assert config.first_tool == EXPECTED_FIRST_TOOL[config_name]
        assert config.first_tool in bound_ids

        assert instruction.startswith("LOW-LEVEL DECOMPOSITION MODE")
        for tool_id in bound_ids:
            assert tool_id in instruction
        assert "registered and bound for this node" in instruction
        role = {
            "general-purpose-argument-finder": "argument_finder",
            "general-purpose-argument-analyst": "argument_analyst",
            "general-purpose-finaliser": "finaliser",
        }[config_name]
        assert _DELEGATION_MANDATES[role] in instruction


def test_finder_mandate_requires_retrieval_and_document_handoff() -> None:
    tool_ids = SUBAGENTS_MAP["argument_finder"]
    instruction = _delegation_instruction("argument_finder", tool_ids)

    assert "search_documents" in instruction
    assert "read_document" in instruction
    assert "document_id" in instruction
    assert "verbatim" in instruction
    assert "claim" in instruction
    assert "evidence" in instruction
    assert "combination" in instruction

    for tool_id in tool_ids:
        assert tool_id in instruction
    # Only this role's bound subagents are named.
    for other in ("stylist", "framer", "deduplicator"):
        assert other not in instruction


def test_analyst_mandate_requires_styling_and_framing_delegation() -> None:
    tool_ids = SUBAGENTS_MAP["argument_analyst"]
    instruction = _delegation_instruction("argument_analyst", tool_ids)

    assert "styling" in instruction
    assert "framing" in instruction
    assert "verbatim" in instruction
    assert "must not skip" in instruction
    for tool_id in tool_ids:
        assert tool_id in instruction
    for other in ("claim-finder", "evidence-matcher", "argument-combiner",
                  "deduplicator"):
        assert other not in instruction


def test_finaliser_mandate_keeps_report_assembly_and_save_report() -> None:
    tool_ids = SUBAGENTS_MAP["finaliser"]
    instruction = _delegation_instruction("finaliser", tool_ids)

    assert "save_report" in instruction
    assert "assemble" in instruction
    assert "deduplicat" in instruction
    assert "must not be delegated" in instruction
    for tool_id in tool_ids:
        assert tool_id in instruction
    # Only this role's bound subagents are named.
    for other in ("claim-finder", "evidence-matcher", "argument-combiner",
                  "framer"):
        assert other not in instruction
    # Retrieval and report saving are not forbidden in low-level mode.
    assert "do not call `save_report`" not in instruction
    assert "do not use `save_report`" not in instruction
    assert "do not use `search_documents`" not in instruction


def test_low_level_first_tool_falls_back_to_first_bound_subagent() -> None:
    # No deduplicator is bound for the finaliser, so the first bound tool wins.
    subagents = {
        "general-purpose-finaliser": [
            "general-purpose-stylist",
            "general-purpose-framer",
        ]
    }
    stub_node = AsyncMock()
    with patch(
        "agentic_baseline.workflow.low_level.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.low_level.build_agent",
        new_callable=AsyncMock,
    ), patch(
        "agentic_baseline.workflow.low_level.wrap_subagent_as_tool",
        side_effect=_fake_wrap,
    ), patch(
        "agentic_baseline.workflow.low_level.make_agent_node",
        new_callable=AsyncMock,
    ) as mock_make_agent_node:
        mock_make_agent_node.return_value = stub_node
        build_low_level_workflow(
            ["general-purpose-finaliser"],
            subagents,
            "test-experiment",
            _fake_context(),
            _fake_logger(),
        )

    config = mock_make_agent_node.call_args.kwargs["agent_config"]
    assert config.first_tool == "general-purpose-stylist"


def test_select_first_tool_for_argument_finder_prefers_retrieval() -> None:
    from agentic_baseline.workflow.low_level import _select_first_tool

    assert (
        _select_first_tool(
            "argument_finder",
            ["general-purpose-claim-finder", "general-purpose-evidence-matcher"],
        )
        == "search_documents"
    )
    # Explicit bound base tools are honoured.
    assert (
        _select_first_tool(
            "argument_finder",
            ["general-purpose-claim-finder"],
            bound_tool_names=["search_documents"],
        )
        == "search_documents"
    )


def test_select_first_tool_falls_back_when_retrieval_tool_absent() -> None:
    from agentic_baseline.workflow.low_level import _select_first_tool

    assert (
        _select_first_tool(
            "argument_finder",
            ["general-purpose-claim-finder", "general-purpose-evidence-matcher"],
            bound_tool_names=["read_document"],
        )
        == "general-purpose-claim-finder"
    )


def test_select_first_tool_for_analyst_and_finaliser_unchanged() -> None:
    from agentic_baseline.workflow.low_level import _select_first_tool

    assert (
        _select_first_tool(
            "argument_analyst",
            ["general-purpose-framer", "general-purpose-stylist"],
        )
        == "general-purpose-stylist"
    )
    assert (
        _select_first_tool(
            "finaliser",
            ["general-purpose-stylist", "general-purpose-deduplicator"],
        )
        == "general-purpose-deduplicator"
    )
    assert (
        _select_first_tool("finaliser", ["general-purpose-stylist"])
        == "general-purpose-stylist"
    )


def test_subagents_are_built_with_loop_guard_middleware() -> None:
    import asyncio

    from langchain.agents.middleware import (
        ModelCallLimitMiddleware,
        ToolCallLimitMiddleware,
    )

    from agentic_baseline.workflow import low_level
    from agentic_baseline.workflow.delegation import (
        SUBAGENT_MAX_MODEL_CALLS,
        SUBAGENT_MAX_TOOL_CALLS,
    )

    with patch(
        "agentic_baseline.workflow.low_level.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.low_level.build_agent",
        new_callable=AsyncMock,
    ) as mock_build_agent, patch(
        "agentic_baseline.workflow.low_level.wrap_subagent_as_tool",
        side_effect=_fake_wrap,
    ):
        asyncio.run(
            low_level._build_subagent_tools(
                ["general-purpose-claim-finder"],
                _fake_context(),
                _fake_logger(),
                agent_id="general-purpose-argument-finder",
            )
        )

    middleware = mock_build_agent.call_args.kwargs["middleware_extra"]
    assert [type(item) for item in middleware] == [
        ModelCallLimitMiddleware,
        ToolCallLimitMiddleware,
    ]
    assert middleware[0].run_limit == SUBAGENT_MAX_MODEL_CALLS
    assert middleware[1].run_limit == SUBAGENT_MAX_TOOL_CALLS
    assert all(item.exit_behavior == "end" for item in middleware)

    # The loop guards must never exceed the recursion budget they protect.
    from agentic_baseline.workflow.delegation import RECURSION_LIMIT

    assert SUBAGENT_MAX_MODEL_CALLS < RECURSION_LIMIT
    assert SUBAGENT_MAX_TOOL_CALLS < RECURSION_LIMIT


def test_subagent_call_limits_leave_room_for_compliant_run() -> None:
    # A fully compliant claim finder may use 5 searches + 3 reads and then a
    # summary, so the guards must not truncate its 9th model call.
    from agentic_baseline.workflow.delegation import (
        SUBAGENT_MAX_MODEL_CALLS,
        SUBAGENT_MAX_TOOL_CALLS,
    )

    assert SUBAGENT_MAX_TOOL_CALLS >= 10
    assert SUBAGENT_MAX_MODEL_CALLS >= 9
