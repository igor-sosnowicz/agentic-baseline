"""Tests for the shared :func:`make_agent_node` node factory.

No model or API calls are made: ``load_agent_config`` and ``build_agent`` are
patched with lightweight fakes.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agentic_baseline.agent_states import GeneralAgentState
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.workflow.nodes import make_agent_node

SAVED_REPORT = {
    "status": "saved",
    "report_id": "rep-123",
    "file_path": "/tmp/reports/rep-123.json",
}


def _fake_agent_config(name: str = "general-purpose-finaliser") -> AgentConfig:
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


async def _build_node(
    response: dict,
    output_fields: list[str],
    extra_instruction: str | None = None,
    exception: Exception | None = None,
):
    fake_agent = SimpleNamespace(
        ainvoke=AsyncMock(return_value=response, side_effect=exception)
    )
    with patch(
        "agentic_baseline.workflow.nodes.load_agent_config",
        side_effect=_fake_agent_config,
    ), patch(
        "agentic_baseline.workflow.nodes.build_agent",
        new_callable=AsyncMock,
    ) as mock_build_agent:
        mock_build_agent.return_value = fake_agent
        node = await make_agent_node(
            agent_config_name="general-purpose-finaliser",
            input_fields=["analysis_results", "argument_candidates"],
            output_fields=output_fields,
            agent_id="general-purpose-finaliser",
            context=_fake_context(),
            logger=_fake_logger(),
            model_name="gemini-2.5-flash",
            extra_instruction=extra_instruction,
        )
    return node, fake_agent


def test_make_agent_node_captures_saved_report() -> None:
    response = {
        "messages": [
            HumanMessage(content="Assemble the report."),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "save_report",
                        "args": {"title": "T", "summary": "S"},
                        "id": "call_1",
                    }
                ],
            ),
            ToolMessage(
                content=json.dumps(SAVED_REPORT),
                tool_call_id="call_1",
            ),
            AIMessage(content="Report saved."),
        ]
    }

    async def scenario():
        node, fake_agent = await _build_node(
            response,
            ["final_report", "report_answer", "status", "errors"],
        )
        outputs = await node(
            {
                "task": "Find counterarguments",
                "analysis_results": ["analysis"],
                "argument_candidates": ["candidate"],
            },
            None,
        )
        return outputs, fake_agent

    outputs, fake_agent = asyncio.run(scenario())

    assert outputs["final_report"] == {
        "report_id": "rep-123",
        "file_path": "/tmp/reports/rep-123.json",
    }
    assert outputs["status"] == "completed"
    assert outputs["report_answer"] == "Report saved."

    # The node builds messages from the task and configured input fields.
    sent_state = fake_agent.ainvoke.call_args.args[0]
    sent_message = sent_state["messages"][0]
    assert isinstance(sent_message, HumanMessage)
    assert "Find counterarguments" in sent_message.content
    assert "analysis_results" in sent_message.content
    assert "argument_candidates" in sent_message.content


def test_make_agent_node_wraps_scalar_list_fields_in_lists() -> None:
    response = {
        "messages": [AIMessage(content="ok")],
        "argument_candidates": "a single candidate",
    }

    async def scenario():
        node, _ = await _build_node(
            response, ["argument_candidates", "errors"]
        )
        return await node({"task": "Find arguments"}, None)

    outputs = asyncio.run(scenario())

    assert outputs["argument_candidates"] == ["a single candidate"]
    # List fields are returned as lists so LangGraph can merge with operator.add.
    assert isinstance(outputs["errors"], list)


def test_make_agent_node_success_never_writes_agent_text_to_errors() -> None:
    answer = "The corpus supports a counterargument: religion and science differ."

    async def scenario():
        node, _ = await _build_node(
            {"messages": [AIMessage(content=answer)]},
            ["report_answer", "errors"],
        )
        return await node({"task": "Find counterarguments"}, None)

    outputs = asyncio.run(scenario())

    assert outputs["report_answer"] == answer
    # Regression: "errors" is the exception channel, not a dump for the
    # finaliser's normal answer.
    assert outputs["errors"] == []


def test_make_agent_node_exception_yields_non_empty_errors() -> None:
    async def scenario():
        node, _ = await _build_node(
            {"messages": []},
            ["argument_candidates", "errors"],
            exception=RuntimeError("boom"),
        )
        return await node({"task": "Find arguments"}, None)

    outputs = asyncio.run(scenario())

    assert set(outputs) == {"errors"}
    assert outputs["errors"]
    assert "RuntimeError" in outputs["errors"][0]
    assert "boom" in outputs["errors"][0]


def test_make_agent_node_appends_extra_tools_before_build() -> None:
    extra_tool = SimpleNamespace(name="wrapped-subagent")

    async def scenario():
        fake_agent = SimpleNamespace(ainvoke=AsyncMock(return_value={"messages": []}))
        with patch(
            "agentic_baseline.workflow.nodes.load_agent_config",
            side_effect=_fake_agent_config,
        ), patch(
            "agentic_baseline.workflow.nodes.build_agent",
            new_callable=AsyncMock,
        ) as mock_build_agent:
            mock_build_agent.return_value = fake_agent
            await make_agent_node(
                agent_config_name="general-purpose-argument-finder",
                input_fields=["task"],
                output_fields=["argument_candidates", "errors"],
                agent_id="general-purpose-argument-finder",
                context=_fake_context(),
                logger=_fake_logger(),
                model_name="gemini-2.5-flash",
                extra_tools=[extra_tool],
            )
        return mock_build_agent.call_args.args[0]

    built_config = asyncio.run(scenario())
    assert built_config.tools == [extra_tool]


def test_make_agent_node_prepends_extra_instruction_to_user_message() -> None:
    instruction = (
        "LOW-LEVEL DECOMPOSITION MODE\n"
        "You MUST call at least one of these subagent tools."
    )

    async def scenario():
        node, fake_agent = await _build_node(
            {"messages": [AIMessage(content="ok")]},
            ["argument_candidates", "errors"],
            extra_instruction=instruction,
        )
        await node(
            {"task": "Find arguments", "analysis_results": ["analysis"]},
            None,
        )
        return fake_agent

    fake_agent = asyncio.run(scenario())
    sent_message = fake_agent.ainvoke.call_args.args[0]["messages"][0]

    assert isinstance(sent_message, HumanMessage)
    assert sent_message.content.startswith(instruction)
    # The original task content must still be present, after the instruction.
    assert sent_message.content.index("Task:") > sent_message.content.index(
        instruction
    )
