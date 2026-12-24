
import pytest

from agentic_baseline.agents import build_agent, load_agent_config


@pytest.mark.anyio
async def test_general_purpose_agent_can_be_built():
    agent = await build_agent("general-purpose")

    assert agent is not None


@pytest.mark.anyio
async def test_general_purpose_has_document_tools():
    agent = await build_agent("general-purpose")

    assert agent is not None

    graph = agent.get_graph()
    graph_nodes = graph.nodes

    node_names = set(graph_nodes.keys())

    assert "tools" in node_names

    tool_names = {tool.name for tool in load_agent_config("general-purpose").tools}

    assert "search_documents" in tool_names
    assert "read_document" in tool_names
