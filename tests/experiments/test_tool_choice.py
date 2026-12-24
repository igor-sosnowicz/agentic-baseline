"""Regression tests for ``tool_choice`` handling in :func:`build_agent`.

These tests never touch the network. ``_build_chat_model`` is monkeypatched to
return a recording fake chat model, so building and invoking the agent exercises
the real ``create_agent`` graph construction and the middleware added for
``tool_choice``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from agentic_baseline import agents
from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.agents import build_agent
from agentic_baseline.constants import PROJECT_ROOT
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.reporting.schemas import Report
from agentic_baseline.tools.api import (
    read_document,
    save_report,
    search_documents,
)

TOOL_NAMES = ["search_documents", "read_document", "save_report"]


class _RecordingChatModel(BaseChatModel):
    """Fake chat model that records every ``bind_tools`` call."""

    bind_calls: list[dict[str, Any]] = Field(default_factory=list)
    responses: list[AIMessage] = Field(default_factory=list)
    cursor: int = 0

    @property
    def _llm_type(self) -> str:
        return "recording-fake"

    def bind_tools(
        self,
        tools: Any,
        *,
        tool_choice: Any = None,
        **kwargs: Any,
    ) -> Any:
        self.bind_calls.append(
            {
                "tool_choice": tool_choice,
                "tools": [getattr(tool, "name", str(tool)) for tool in tools],
                "kwargs": dict(kwargs),
            }
        )
        return super().bind(tools=tools, tool_choice=tool_choice, **kwargs)

    def _generate(
        self,
        messages: Any,
        stop: Any = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        response = self.responses[self.cursor]
        self.cursor += 1
        return ChatResult(generations=[ChatGeneration(message=response)])


def _make_config(
    *, tool_choice: str | None, first_tool: str | None = None
) -> AgentConfig:
    return AgentConfig(
        name="tool-choice-test",
        model="test-model",
        model_provider="openrouter",
        reasoning_effort="none",
        tools=[search_documents, read_document, save_report],
        system_prompt_path=PROJECT_ROOT / "prompts" / "task-specific.md",
        agent_state=GeneralAgentState,
        response_format=ProviderStrategy(Report),
        tool_choice=tool_choice,
        first_tool=first_tool,
    )


def _report_json() -> str:
    return json.dumps(
        {
            "title": "Test report",
            "summary": "A report produced by the fake model.",
            "findings": [
                {
                    "title": "Finding",
                    "description": "A finding.",
                    "source_ids": [],
                }
            ],
            "arguments": [],
            "relations": [],
            "sources": [],
        }
    )


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> _RecordingChatModel:
    fake = _RecordingChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_documents",
                        "args": {"query": "religion science"},
                        "id": "call_search_1",
                    }
                ],
            ),
            AIMessage(content=_report_json()),
        ]
    )
    monkeypatch.setattr(
        agents,
        "_build_chat_model",
        lambda provider, model_name: fake,
    )
    return fake


def test_tool_choice_agent_has_tools_node(
    fake_model: _RecordingChatModel,
) -> None:
    graph = asyncio.run(build_agent(_make_config(tool_choice="required")))

    assert "tools" in graph.nodes

    tool_node = graph.nodes["tools"].bound
    assert set(tool_node.tools_by_name) == set(TOOL_NAMES)


def test_tool_choice_is_forced_on_first_call_then_released(
    fake_model: _RecordingChatModel,
) -> None:
    graph = asyncio.run(build_agent(_make_config(tool_choice="required")))

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [{"role": "user", "content": "Find counterarguments."}]}
        )
    )

    assert len(fake_model.bind_calls) == 2
    assert fake_model.bind_calls[0]["tool_choice"] == "required"
    assert fake_model.bind_calls[0]["tools"] == TOOL_NAMES
    # Once a tool result exists, the model must be free to answer.
    assert fake_model.bind_calls[1]["tool_choice"] is None
    assert isinstance(result["structured_response"], Report)


def test_no_tool_choice_leaves_model_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _RecordingChatModel(
        responses=[AIMessage(content=_report_json())],
    )
    monkeypatch.setattr(
        agents,
        "_build_chat_model",
        lambda provider, model_name: fake,
    )

    graph = asyncio.run(build_agent(_make_config(tool_choice=None)))

    assert "tools" in graph.nodes
    result = asyncio.run(
        graph.ainvoke(
            {"messages": [{"role": "user", "content": "Find counterarguments."}]}
        )
    )

    assert fake.bind_calls[0]["tool_choice"] is None
    assert isinstance(result["structured_response"], Report)


def test_first_tool_is_forced_on_first_call_then_released(
    fake_model: _RecordingChatModel,
) -> None:
    graph = asyncio.run(
        build_agent(_make_config(tool_choice=None, first_tool="search_documents"))
    )

    result = asyncio.run(
        graph.ainvoke(
            {"messages": [{"role": "user", "content": "Find counterarguments."}]}
        )
    )

    assert len(fake_model.bind_calls) == 2
    assert fake_model.bind_calls[0]["tool_choice"] == {
        "type": "function",
        "function": {"name": "search_documents"},
    }
    # After a ToolMessage exists the exact-tool constraint must be released.
    assert fake_model.bind_calls[1]["tool_choice"] is None
    assert isinstance(result["structured_response"], Report)
