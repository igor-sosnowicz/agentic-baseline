"""
Shared node factory for multi-agent decomposition workflows.

Each node wraps a langchain agent (built via :func:`agentic_baseline.agents.build_agent`)
as a LangGraph async node. A node reads only the fields it needs from the shared
:class:`~agentic_baseline.workflow.state.AgentState`, invokes its agent, and writes
back only the fields it produces.

List-typed state fields (found_documents, research_results, analysis_results,
claims, evidence, argument_candidates, argument_pairs, errors) are returned as
lists so LangGraph merges them with :func:`operator.add`. Scalar/dict fields
(final_report, report_answer, status) are returned as single values to be
overwritten.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

from langchain.tools import BaseTool
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from agentic_baseline.agents import build_agent, load_agent_config
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.monitoring.callbacks import ExperimentCallbackHandler
from agentic_baseline.workflow.errors import format_error
from agentic_baseline.workflow.state import AgentState

# AgentState fields whose values are lists and are merged with operator.add.
_LIST_STATE_FIELDS: frozenset[str] = frozenset(
    {
        "found_documents",
        "research_results",
        "analysis_results",
        "claims",
        "evidence",
        "argument_candidates",
        "argument_pairs",
        "errors",
    }
)


def _is_list_state_field(field: str) -> bool:
    """Return True if the state field holds a list merged via operator.add."""
    return field in _LIST_STATE_FIELDS


def _render_value(value: Any) -> str:
    """Render a state value as text for inclusion in a user message."""
    if isinstance(value, dict):
        return "\n".join(f"- {key}: {item}" for key, item in value.items())
    if isinstance(value, (list, tuple, set)):
        return "\n".join(f"- {item}" for item in value)
    return str(value)


def _build_messages(
    state: AgentState,
    input_fields: list[str],
    extra_instruction: str | None = None,
) -> list[HumanMessage]:
    """Build the user message(s) from the workflow task and requested input fields."""
    parts: list[str] = []
    if extra_instruction:
        parts.append(extra_instruction)
    task = state.get("task")
    if task:
        parts.append(f"Task:\n{task}")
    for field in input_fields:
        value = state.get(field)
        if value is None:
            continue
        parts.append(f"{field}:\n{_render_value(value)}")
    if not parts:
        parts.append("Task:\n(no task provided)")
    return [HumanMessage(content="\n\n".join(parts))]


def _extract_structured(response: dict[str, Any], field: str) -> Any:
    """Extract a field from the agent's structured output, if present."""
    structured = response.get("structured_response")
    if structured is None:
        return None
    if isinstance(structured, dict):
        return structured.get(field)
    return getattr(structured, field, None)


def _last_message_content(response: dict[str, Any]) -> str | None:
    """Return the content of the last message in the response, if any."""
    messages = response.get("messages") or []
    if not messages:
        return None
    last = messages[-1]
    content = getattr(last, "content", None)
    if content is None and isinstance(last, dict):
        content = last.get("content")
    return content if isinstance(content, str) else None


_REPORT_ID_PATTERN = re.compile(r"""['"]report_id['"]\s*:\s*['"]([^'"]+)['"]""")
_REPORT_PATH_PATTERN = re.compile(r"""['"]file_path['"]\s*:\s*['"]([^'"]+)['"]""")


def _message_text(message: Any) -> str | None:
    """Return a message's content as text, if it has any."""
    content = getattr(message, "content", None)
    if content is None and isinstance(message, dict):
        content = message.get("content")
    if content is None:
        return None
    return content if isinstance(content, str) else str(content)


def _parse_saved_report(text: str) -> dict[str, Any] | None:
    """Parse a ``save_report`` tool result from ``text``.

    The tool returns JSON, but LangChain may hand it back as a JSON string, a
    Python ``repr``, or a wrapped ``ToolMessage`` representation. Returns a
    ``{"report_id": ..., "file_path": ...}`` dict when a report id is found.
    """
    if "report_id" not in text:
        return None

    stripped = text.strip()
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(stripped)
        except (ValueError, SyntaxError, TypeError):
            continue
        if isinstance(parsed, dict) and parsed.get("report_id"):
            return {
                "report_id": str(parsed["report_id"]),
                "file_path": parsed.get("file_path"),
            }

    # Fallback for stringified/wrapped outputs (e.g. a ToolMessage repr).
    report_id_match = _REPORT_ID_PATTERN.search(text)
    if report_id_match is None:
        return None
    path_match = _REPORT_PATH_PATTERN.search(text)
    return {
        "report_id": report_id_match.group(1),
        "file_path": path_match.group(1) if path_match is not None else None,
    }


def _find_saved_report(response: dict[str, Any]) -> dict[str, Any] | None:
    """Return the last saved report found in a response's messages.

    Scans messages in reverse order and inspects each message's content
    (string or dict), so a ``save_report`` result is found whether it arrives
    as a ``ToolMessage``, a dict-shaped content, or plain text.
    """
    messages = response.get("messages") or []
    for message in reversed(messages):
        text = _message_text(message)
        if text is None:
            continue
        saved_report = _parse_saved_report(text)
        if saved_report is not None:
            return saved_report
    return None


def _coerce(field: str, value: Any) -> Any:
    """Coerce an extracted value to the shape expected by AgentState."""
    if value is None:
        return None
    if _is_list_state_field(field):
        if isinstance(value, list):
            return list(value)
        return [value]
    return value


async def make_agent_node(
    agent_config_name: str,
    input_fields: list[str],
    output_fields: list[str],
    agent_id: str,
    context,          # RunContext
    logger,           # EventLogger
    model_name: str,
    extra_tools: list[BaseTool] | None = None,
    extra_instruction: str | None = None,
    agent_config: AgentConfig | None = None,
) -> Callable[[AgentState, RunnableConfig], Awaitable[dict[str, Any]]]:
    """
    Build a LangGraph node function around build_agent(load_agent_config(agent_config_name)).

    The agent is built once when the node is created and cached in the closure,
    so it is reused for every invocation rather than rebuilt each time.

    The node:
      1. Reads state["task"] and the configured input_fields.
      2. Builds messages from the task and input state.
      3. Invokes agent.ainvoke with {"messages": [...]} and an
         ExperimentCallbackHandler attached through RunnableConfig.
      4. Extracts output_fields from state updates, then structured output,
         then the last message content.
      5. Replaces ``final_report`` with the saved-report reference and sets
         ``status`` to ``"completed"`` when the agent called ``save_report``.
      6. Returns a dict with only output_fields (plus "errors" on failure) so
         LangGraph merges list fields via operator.add and overwrites scalars.

    Args:
        agent_config_name: Filename (without extension) of the agent config.
        input_fields: State fields read by this node.
        output_fields: State fields written back by this node.
        agent_id: Stable id of the agent, used for monitoring.
        context: RunContext used for monitoring callbacks.
        logger: EventLogger used to record node lifecycle events.
        model_name: Model name used for monitoring callbacks.
        extra_tools: Additional tools (e.g. wrapped subagents) appended to the
            agent's configured tools before the agent is built.
        extra_instruction: Prepended to the user message (before ``Task:``) when
            set. Low-level workflows use it to mandate subagent delegation.
        agent_config: Pre-loaded (and possibly pre-configured) agent config. When
            omitted, it is loaded from ``agent_config_name``.

    Returns:
        An async LangGraph node callable with signature (state, config).
    """
    if agent_config is None:
        agent_config = load_agent_config(agent_config_name)
    if extra_tools:
        agent_config.tools = [*agent_config.tools, *extra_tools]
    agent: CompiledStateGraph = await build_agent(agent_config)

    async def node(
        state: AgentState, config: RunnableConfig | None = None
    ) -> dict[str, Any]:
        runnable_config: RunnableConfig = dict(config or {})
        runnable_config["callbacks"] = [
            ExperimentCallbackHandler(
                context=context,
                logger=logger,
                agent_id=agent_id,
                model_name=model_name,
            )
        ]

        logger.log(
            "node_start",
            agent_id=agent_id,
            node=agent_config_name,
            input_fields=input_fields,
            output_fields=output_fields,
        )

        try:
            messages = _build_messages(state, input_fields, extra_instruction)
            response = await agent.ainvoke(
                {"messages": messages}, config=runnable_config
            )
        except Exception as exc:  # noqa: BLE001 - degrade gracefully on agent failure
            message = format_error(agent_config_name, None, exc)
            logger.log(
                "node_error",
                agent_id=agent_id,
                node=agent_config_name,
                error=message,
            )
            return {"errors": [message]}

        outputs: dict[str, Any] = {}
        for field in output_fields:
            # COLLISION: "errors" is both a declared workflow output field and
            # the AgentState channel for caught node exceptions (merged with
            # operator.add). An agent response has no "errors" key, so the
            # fallback below would otherwise write the agent's final answer
            # (e.g. the finaliser's report text) into "errors", and the
            # orchestrator would report a successful run as NodeError. Only
            # the exception path may populate this field.
            if field == "errors":
                outputs["errors"] = []
                continue
            if field in response:
                value = response[field]
            else:
                value = _extract_structured(response, field)
                if value is None:
                    value = _last_message_content(response)
            outputs[field] = _coerce(field, value)

        saved_report = _find_saved_report(response)
        if saved_report is not None and "final_report" in output_fields:
            outputs["final_report"] = {
                "report_id": saved_report["report_id"],
                "file_path": saved_report.get("file_path"),
            }
            if "status" in output_fields:
                outputs["status"] = "completed"

        logger.log(
            "node_end",
            agent_id=agent_id,
            node=agent_config_name,
            output_fields=list(outputs.keys()),
        )
        return outputs

    return node


async def build_top_level_nodes(
    agent_names: list[str],
    context,          # RunContext
    logger,           # EventLogger
) -> dict[str, Callable[[AgentState, RunnableConfig], Awaitable[dict[str, Any]]]]:
    """
    Build a dict of node_name -> node function for the top-level agents.

    Each returned node reads only ``task`` from state and declares no output
    fields; callers should rebind or wrap nodes with the input_fields and
    output_fields appropriate to each agent.

    Args:
        agent_names: Names of the agent configs to turn into nodes.
        context: RunContext used for monitoring callbacks.
        logger: EventLogger used to record node lifecycle events.

    Returns:
        A mapping from agent name to its async node callable.
    """
    nodes: dict[
        str, Callable[[AgentState, RunnableConfig], Awaitable[dict[str, Any]]]
    ] = {}
    for name in agent_names:
        agent_config = load_agent_config(name)
        model_name = agent_config.model
        nodes[name] = await make_agent_node(
            agent_config_name=name,
            input_fields=["task"],
            output_fields=[],
            agent_id=name,
            context=context,
            logger=logger,
            model_name=model_name,
        )
    return nodes
