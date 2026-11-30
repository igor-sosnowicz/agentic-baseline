
"""
Low-level (explicit delegation) LangGraph workflow.

Same three top-level nodes as the high-level workflow
(``argument_finder -> argument_analyst -> finaliser -> END``), but each
top-level agent node is augmented with subagent tools built through
:func:`wrap_subagent_as_tool`.

Subagent delegation mapping (from ``experiments.yaml``, ``low_level``
experiment)::

    argument_finder -> claim_finder, evidence_matcher, argument_combiner
    argument_analyst -> stylist, framer
    finaliser -> stylist, deduplicator
"""

import asyncio
import concurrent.futures
import itertools
from typing import Any

from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
)
from langchain.tools import BaseTool
from langgraph.graph import END
from langgraph.graph.state import CompiledStateGraph, StateGraph

from agentic_baseline.agents import build_agent, load_agent_config
from agentic_baseline.workflow.delegation import (
    MAX_GRAPH_STEPS,
    MAX_TOOL_CALLS_PER_NODE,
    RECURSION_LIMIT,
    SUBAGENT_MAX_MODEL_CALLS,
    SUBAGENT_MAX_TOOL_CALLS,
    wrap_subagent_as_tool,
)
from agentic_baseline.workflow.nodes import make_agent_node
from agentic_baseline.workflow.roles import role_of
from agentic_baseline.workflow.state import AgentState

# Subagent delegation mapping (from experiments.yaml, low_level experiment),
# keyed by canonical role.
SUBAGENTS_MAP: dict[str, list[str]] = {
    "argument_finder": ["claim_finder", "evidence_matcher", "argument_combiner"],
    "argument_analyst": ["stylist", "framer"],
    "finaliser": ["stylist", "deduplicator"],
}

# Suffix of the subagent tool that each parent role must call first. Compared
# separator-insensitively so both hyphenated config ids and short role names
# (e.g. ``general-purpose-claim-finder`` and ``claim_finder``) match.
_FIRST_TOOL_SUFFIX: dict[str, str] = {
    "argument_finder": "claim-finder",
    "argument_analyst": "stylist",
    "finaliser": "deduplicator",
}

#: Role-specific delegation mandates for low-level decomposition mode.
#:
#: These replace a single blanket mandate that forbade every parent from doing
#: any of the work itself: the finder must retrieve before delegating, the
#: analyst may reason but must delegate styling/framing, and the finaliser
#: must assemble and save the report itself after delegating deduplication.
_DELEGATION_MANDATES: dict[str, str] = {
    "argument_finder": (
        "Retrieve first with `search_documents`/`read_document`. Then delegate "
        "claim discovery, evidence matching and argument combination to the "
        "bound subagents. In every subagent task include the retrieved "
        "`document_id`s and verbatim excerpts so the subagent does not need to "
        "re-discover them."
    ),
    "argument_analyst": (
        "Analyse the supplied candidates, then delegate styling and framing to "
        "the bound subagents, passing the argument text and evidence verbatim. "
        "You may reason about the material yourself; you must not skip the "
        "styling/framing delegation."
    ),
    "finaliser": (
        "Delegate deduplication to the bound deduplicator, passing it the full "
        "candidate list verbatim. After its result, YOU assemble the final "
        "report and persist it with `save_report`; report assembly and saving "
        "are your responsibility and must not be delegated."
    ),
}

#: Fallback for an unrecognised role; never forbids retrieval or save_report.
_DEFAULT_DELEGATION_MANDATE = (
    "Use the bound subagent tools for the specialised work they provide, "
    "while keeping retrieval, report assembly and saving with your own base "
    "tools."
)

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

    :func:`build_agent` is async, while the public workflow builder keeps a
    synchronous signature per the interface contract. Falls back to a worker
    thread when an event loop is already running (e.g. when called from an
    async test).
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    def _runner() -> object:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_runner).result()


async def _build_subagent_tools(
    subagent_names: list[str],
    context: Any,
    logger: Any,
    agent_id: str,
) -> list[BaseTool]:
    """
    Build a subagent graph for each name and wrap it as a LangChain tool.

    Each subagent graph is built via ``await build_agent(...)`` and wrapped with
    :func:`wrap_subagent_as_tool` so the parent agent can delegate to it.
    Subagents run with base tools only (delegation depth 1), and are guarded by
    model/tool call limits so a search loop cannot exhaust the parent's
    recursion budget.
    """
    tools: list[BaseTool] = []
    for subagent_name in subagent_names:
        subagent_config = load_agent_config(subagent_name)
        subagent_graph = await build_agent(
            subagent_config,
            middleware_extra=[
                ModelCallLimitMiddleware(
                    run_limit=SUBAGENT_MAX_MODEL_CALLS,
                    exit_behavior="end",
                ),
                ToolCallLimitMiddleware(
                    run_limit=SUBAGENT_MAX_TOOL_CALLS,
                    exit_behavior="end",
                ),
            ],
        )
        tool = wrap_subagent_as_tool(
            subagent_graph=subagent_graph,
            subagent_id=subagent_name,
            context=context,
            logger=logger,
            agent_id=agent_id,
            model_name=subagent_config.model,
        )
        tools.append(tool)
    return tools


def _subagents_for(
    subagents_map: dict[str, list[str]], agent_name: str
) -> list[str]:
    """Return the subagent names declared for ``agent_name``.

    First tries the exact full config name as a key, then falls back to the
    canonical role resolved through :func:`role_of`.
    """
    if agent_name in subagents_map:
        return subagents_map[agent_name]

    role = role_of(agent_name)
    if role in subagents_map:
        return subagents_map[role]

    return []



def _delegation_instruction(role: str, tool_ids: list[str]) -> str:
    """Build the low-level delegation mandate for a parent agent.

    The instruction names the exact registered subagent tool ids bound to this
    node, so the model cannot confuse them with the parent's own base tools.
    """
    listed_tools = ", ".join(f"`{tool_id}`" for tool_id in tool_ids)
    mandate = _DELEGATION_MANDATES.get(role, _DEFAULT_DELEGATION_MANDATE)
    return (
        "LOW-LEVEL DECOMPOSITION MODE\n"
        f"You are the `{role}` parent agent. The following subagent delegation "
        f"tools are registered and bound for this node: {listed_tools}.\n"
        f"{mandate}"
    )


def _select_first_tool(
    role: str,
    tool_ids: list[str],
    bound_tool_names: list[str] | None = None,
) -> str | None:
    """Pick the tool the node must call first.

    Retrieval must happen before delegation: for ``argument_finder`` the first
    tool is ``search_documents`` when that base tool is bound, otherwise the
    claim finder previously ran with no document context. For all other roles
    the role's expected subagent (stylist, deduplicator) is preferred, falling
    back deterministically to the first bound subagent tool.

    Args:
        role: Canonical role of the parent agent.
        tool_ids: Names of the subagent tools bound to the node.
        bound_tool_names: Names of the parent's base tools. When ``None`` the
            caller asserts that base retrieval tools are available (used by
            direct unit tests of the selection logic).
    """
    base_tool_names = (
        ["search_documents"] if bound_tool_names is None else bound_tool_names
    )
    if role == "argument_finder" and "search_documents" in base_tool_names:
        return "search_documents"

    if not tool_ids:
        return None

    expected_suffix = _FIRST_TOOL_SUFFIX.get(role)
    if expected_suffix is not None:
        for tool_id in tool_ids:
            if tool_id.replace("_", "-").endswith(expected_suffix):
                return tool_id

    return tool_ids[0]


def build_low_level_workflow(
    agent_configs: list[str],
    subagents_map: dict[str, list[str]],
    experiment_name: str,
    context: Any,
    logger: Any,
) -> CompiledStateGraph:
    """
    Build a linear low-level workflow StateGraph over AgentState.

    The graph mirrors the high-level workflow
    (``argument_finder -> argument_analyst -> finaliser -> END``), but each
    top-level agent node is augmented with the subagent tools declared in
    ``subagents_map`` for that agent.

    Args:
        agent_configs: Agent configuration names in execution order.
        subagents_map: Mapping of agent name to its subagent names.
        experiment_name: Name of the experiment (carried by the run context
            for monitoring/traceability).
        context: :class:`RunContext` for the current run.
        logger: :class:`EventLogger` for monitoring events.

    Returns:
        A compiled :class:`CompiledStateGraph` with
        ``recursion_limit`` set to :data:`RECURSION_LIMIT`,
        ``max_tool_calls_per_node`` set to :data:`MAX_TOOL_CALLS_PER_NODE`,
        and ``max_graph_steps`` set to :data:`MAX_GRAPH_STEPS`.
    """

    async def _build() -> CompiledStateGraph:
        nodes: dict[str, Any] = {}
        for agent_name in agent_configs:
            role = role_of(agent_name)
            subagent_names = _subagents_for(subagents_map, agent_name)
            extra_tools = await _build_subagent_tools(
                subagent_names, context, logger, agent_id=agent_name
            )
            fields = NODE_FIELD_MAP[role]
            tool_ids = [tool.name for tool in extra_tools]
            extra_instruction = (
                _delegation_instruction(role, tool_ids) if tool_ids else None
            )
            agent_config = load_agent_config(agent_name)
            # Pin the parent's first model call to retrieval (argument finder)
            # or to a bound subagent tool so delegation cannot be skipped in
            # low-level mode.
            agent_config.first_tool = _select_first_tool(
                role,
                tool_ids,
                bound_tool_names=[tool.name for tool in agent_config.tools],
            )

            nodes[agent_name] = await make_agent_node(
                agent_config_name=agent_name,
                input_fields=fields["input_fields"],
                output_fields=fields["output_fields"],
                agent_id=agent_name,
                context=context,
                logger=logger,
                model_name=agent_config.model,
                extra_tools=extra_tools,
                extra_instruction=extra_instruction,
                agent_config=agent_config,
            )

        builder = StateGraph(AgentState)

        for name in agent_configs:
            builder.add_node(name, nodes[name])

        builder.set_entry_point(agent_configs[0])
        for current, following in itertools.pairwise(agent_configs):
            builder.add_edge(current, following)
        builder.add_edge(agent_configs[-1], END)

        graph = builder.compile()
        # Runtime limits attached to the compiled graph. Callers should also
        # pass config={"recursion_limit": RECURSION_LIMIT} (and any
        # step/tool-call limits) when invoking the graph.
        graph.recursion_limit = RECURSION_LIMIT
        graph.max_tool_calls_per_node = MAX_TOOL_CALLS_PER_NODE
        graph.max_graph_steps = MAX_GRAPH_STEPS
        return graph

    return _run_async(_build())
