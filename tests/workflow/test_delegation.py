"""Tests for wrapping subagent graphs as delegation tools."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from langchain_core.messages import AIMessage, HumanMessage

from agentic_baseline.workflow.delegation import (
    RECURSION_LIMIT,
    wrap_subagent_as_tool,
)


def _fake_context() -> SimpleNamespace:
    return SimpleNamespace(run_id="test-run-1")


def _fake_logger() -> SimpleNamespace:
    return SimpleNamespace(log=lambda *args, **kwargs: None)


def test_delegation_tool_accepts_task_string_and_returns_text() -> None:
    subagent_graph = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value={
                "messages": [
                    HumanMessage(content="delegated task"),
                    AIMessage(content="subagent answer"),
                ]
            }
        )
    )

    wrapped = wrap_subagent_as_tool(
        subagent_graph=subagent_graph,
        subagent_id="general-purpose-claim-finder",
        context=_fake_context(),
        logger=_fake_logger(),
        agent_id="general-purpose-argument-finder",
        model_name="gemini-2.5-flash",
    )

    result = asyncio.run(wrapped.ainvoke({"task": "Find claims about X"}))

    assert result == "subagent answer"

    call = subagent_graph.ainvoke.call_args
    sent_state = call.args[0]
    assert isinstance(sent_state["messages"][0], HumanMessage)
    assert sent_state["messages"][0].content == "Find claims about X"

    runnable_config = call.kwargs["config"]
    assert runnable_config["recursion_limit"] == RECURSION_LIMIT
    assert runnable_config["callbacks"]


def test_delegation_tool_falls_back_to_stringified_result() -> None:
    subagent_graph = SimpleNamespace(
        ainvoke=AsyncMock(return_value={"messages": [], "other": "value"})
    )

    wrapped = wrap_subagent_as_tool(
        subagent_graph=subagent_graph,
        subagent_id="general-purpose-stylist",
        context=_fake_context(),
        logger=_fake_logger(),
        agent_id="general-purpose-argument-analyst",
        model_name="gemini-2.5-flash",
    )

    result = asyncio.run(wrapped.ainvoke({"task": "Style this"}))

    assert "other" in result
