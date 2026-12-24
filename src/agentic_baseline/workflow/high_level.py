
"""
High-level (no-delegation) LangGraph workflow.

Builds a linear StateGraph over :class:`AgentState`:

    argument_finder -> argument_analyst -> finaliser -> END

Each top-level agent node is created through :func:`make_agent_node` and
receives only the base tools declared in its agent configuration --
delegation is disabled for this workflow.
"""

import asyncio
import concurrent.futures

from langgraph.graph import END
from langgraph.graph.state import CompiledStateGraph, StateGraph

from agentic_baseline.agents import load_agent_config
from agentic_baseline.workflow.delegation import RECURSION_LIMIT
from agentic_baseline.workflow.nodes import make_agent_node
from agentic_baseline.workflow.roles import role_of
from agentic_baseline.workflow.state import AgentState

# Node read/write field mapping (from the design doc), keyed by canonical role.
NODE_FIELD_MAP: dict[str, dict[str, list[str]]] = {
    "argument_finder": {
        "input_fields": ["task"],
        "output_fields": ["argument_candidates", "errors"],
    },
    "argument_analyst": {
        "input_fields": ["argument_candidates"],
        "output_fields": ["analysis_results", "errors"],
    },
    "finaliser": {
        "input_fields": ["analysis_results", "argument_candidates"],
        "output_fields": [
            "final_report",
            "report_answer",
            "status",
            "errors",
        ],
    },
}


def _run_async(coro):
    """
    Run an async coroutine, returning its result.

    Used because :func:`make_agent_node` (and :func:`build_agent`) are async,
    while the public workflow builders keep a synchronous signature per the
    interface contract. Falls back to a worker thread when an event loop is
    already running (e.g. when called from an async test).
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    def _runner() -> object:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_runner).result()


async def _build_nodes(
    agent_configs: list[str],
    context,
    logger,
) -> dict[str, object]:
    """
    Build one node per agent config via :func:`make_agent_node`, using the
    input/output field mapping from the design doc.
    """
    nodes: dict[str, object] = {}
    for name in agent_configs:
        agent_config = load_agent_config(name)
        fields = NODE_FIELD_MAP[role_of(name)]
        nodes[name] = await make_agent_node(
            agent_config_name=name,
            input_fields=fields["input_fields"],
            output_fields=fields["output_fields"],
            agent_id=name,
            context=context,
            logger=logger,
            model_name=agent_config.model,
        )
    return nodes


def build_high_level_workflow(
    agent_configs: list[str],
    experiment_name: str,
    context,
    logger,
) -> CompiledStateGraph:
    """
    Build a linear high-level workflow StateGraph over AgentState.

    Args:
        agent_configs: Agent configuration names in execution order
            (``argument_finder``, ``argument_analyst``, ``finaliser``).
        experiment_name: Name of the experiment (carried by the run context
            for monitoring/traceability).
        context: :class:`RunContext` for the current run.
        logger: :class:`EventLogger` for monitoring events.

    Returns:
        A compiled :class:`CompiledStateGraph` with
        ``recursion_limit`` set to :data:`RECURSION_LIMIT`.
    """
    nodes = _run_async(_build_nodes(agent_configs, context, logger))

    builder = StateGraph(AgentState)

    for name in agent_configs:
        builder.add_node(name, nodes[name])

    builder.set_entry_point(agent_configs[0])
    for current, following in zip(agent_configs, agent_configs[1:]):
        builder.add_edge(current, following)
    builder.add_edge(agent_configs[-1], END)

    graph = builder.compile()
    # Recursion limit attached to the compiled graph. Callers should also pass
    # config={"recursion_limit": RECURSION_LIMIT} when invoking the graph.
    graph.recursion_limit = RECURSION_LIMIT
    return graph
