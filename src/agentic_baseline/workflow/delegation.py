"""
Subagent tool wrapping for depth-limited multi-agent delegation.

Wraps a subagent :class:`~langgraph.graph.state.CompiledStateGraph` as a
LangChain :class:`~langchain.tools.base.BaseTool` so a top-level agent can
delegate work to it. Delegation is limited to depth 1: subagents run with base
tools only and may not spawn further subagents.
"""

from __future__ import annotations

from langchain.tools import BaseTool, tool
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from agentic_baseline.monitoring.callbacks import ExperimentCallbackHandler

#: Maximum tool calls a single node/agent may make in one turn.
MAX_TOOL_CALLS_PER_NODE = 6
#: Maximum recursion depth for graph execution.
#:
#: Raised from 25 because a single low-level parent node may legitimately make
#: several delegated tool calls (one per subagent plus retrieval) before the
#: finaliser runs; 25 was exhausted by ordinary delegation, not by a loop.
RECURSION_LIMIT = 60
#: Maximum number of steps a graph may execute.
MAX_GRAPH_STEPS = 50
#: Runaway-loop guard: maximum tool calls a single delegated subagent may make.
#: Subagents must retrieve and answer, not loop on search tools until the parent
#: hits its recursion limit. Budget: at most 5 searches + 3 reads = 8 tool calls.
SUBAGENT_MAX_TOOL_CALLS = 12
#: Runaway-loop guard: maximum model calls a single delegated subagent may make.
#: A fully compliant claim finder makes at most 5 searches + 3 reads + 1 summary
#: = 9 model calls, so a cap of 8 could truncate a valid run before its answer.
#: 12 keeps headroom above that budget without permitting runaway looping.
SUBAGENT_MAX_MODEL_CALLS = 12


def check_depth_limit(current_depth: int, max_depth: int = 1) -> None:
    """
    Enforce the delegation depth limit.

    Subagents operate at delegation depth 1 and must not delegate further, so
    any attempt to exceed ``max_depth`` raises :class:`ValueError`.

    Args:
        current_depth: The delegation depth being attempted.
        max_depth: The maximum allowed delegation depth (default 1).

    Raises:
        ValueError: If ``current_depth`` exceeds ``max_depth``.
    """
    if current_depth > max_depth:
        raise ValueError(
            "Delegation depth limit exceeded: "
            f"current_depth={current_depth}, max_depth={max_depth}. "
            "Subagents may not delegate further (delegation depth = 1)."
        )


def wrap_subagent_as_tool(
    subagent_graph: CompiledStateGraph,
    subagent_id: str,
    context,          # RunContext
    logger,           # EventLogger
    agent_id: str,
    model_name: str,
) -> BaseTool:
    """
    Wrap a subagent CompiledStateGraph as a LangChain BaseTool named ``subagent_id``.

    When invoked, runs ``subagent_graph.ainvoke(input_state)`` and returns its
    state updates. Delegation depth is enforced at 1: subagents are executed with
    base tools only and cannot spawn further subagents.

    Args:
        subagent_graph: The compiled subagent graph to wrap.
        subagent_id: The name under which the tool is registered.
        context: The run context used for monitoring callbacks.
        logger: The event logger used to record delegation lifecycle events.
        agent_id: The id of the delegating (parent) agent.
        model_name: The model name used for monitoring callbacks.

    Returns:
        A LangChain BaseTool named ``subagent_id``.
    """
    check_depth_limit(1, max_depth=1)

    description = (
        f"Delegate a task to the '{subagent_id}' subagent. "
        "Accepts a task description string and returns the subagent's textual "
        "result. The subagent runs with base tools only and operates at "
        "delegation depth 1, so it cannot delegate further."
    )

    async def _arun(task: str) -> str:
        # "config" is a reserved tool argument name (injected by LangChain), so
        # the RunnableConfig is built here rather than accepted as a parameter.
        runnable_config: RunnableConfig = {
            "callbacks": [
                ExperimentCallbackHandler(
                    context=context,
                    logger=logger,
                    agent_id=agent_id,
                    model_name=model_name,
                )
            ],
            "recursion_limit": RECURSION_LIMIT,
        }

        logger.log(
            "subagent_start",
            subagent_id=subagent_id,
            agent_id=agent_id,
        )
        try:
            result = await subagent_graph.ainvoke(
                {"messages": [HumanMessage(content=task)]},
                config=runnable_config,
            )
        except Exception as exc:
            logger.log(
                "subagent_error",
                subagent_id=subagent_id,
                agent_id=agent_id,
                error=str(exc),
            )
            raise

        logger.log(
            "subagent_end",
            subagent_id=subagent_id,
            agent_id=agent_id,
        )

        messages = result.get("messages") or []
        for message in reversed(messages):
            if isinstance(message, AIMessage):
                content = message.content
                if isinstance(content, str):
                    return content
                return str(content)
        return str(result)

    # tool(name, description=...) returns a decorator factory; the name
    # overrides __name__ and the description is applied to the tool.
    wrapped_tool: BaseTool = tool(subagent_id, description=description)(_arun)
    return wrapped_tool
