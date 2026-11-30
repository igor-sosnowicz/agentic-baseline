"""
Tests for agent configuration YAML files.

Every agent-config YAML under ``agent-configs/`` is checked without making
any API calls:

* it parses with :func:`yaml.safe_load`,
* it declares all required fields,
* every tool name resolves to an export of ``agentic_baseline.tools.api``,
* the ``agent_state`` name resolves to a class in
  ``agentic_baseline.agent_states``,
* ``load_agent_config`` loads it end-to-end, including
  ``response_format`` -> :class:`ProviderStrategy` resolution.
"""

from importlib import import_module
from pathlib import Path

import pytest
import yaml
from langchain.tools import BaseTool
from langchain.agents.structured_output import ProviderStrategy

from agentic_baseline.agents import (
    _resolve_agent_state_by_name,
    _resolve_response_format_by_name,
    _resolve_tool_by_name,
    load_agent_config,
)
from agentic_baseline.data_types import AgentConfig, ArgumentAnalysisResult

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENT_CONFIGS_DIR = REPO_ROOT / "agent-configs"

REQUIRED_FIELDS = (
    "name",
    "model_provider",
    "model",
    "reasoning_effort",
    "tools",
    "system_prompt_path",
    "agent_state",
)

API_MODULE = import_module("agentic_baseline.tools.api")
AGENT_STATES_MODULE = import_module("agentic_baseline.agent_states")

CONFIG_FILES = sorted(AGENT_CONFIGS_DIR.glob("*.yaml"))

GENERAL_PURPOSE_FILES = sorted(
    path
    for path in CONFIG_FILES
    if path.stem == "general-purpose" or path.stem.startswith("general-purpose-")
)
TASK_SPECIFIC_FILES = sorted(
    path
    for path in CONFIG_FILES
    if path.stem == "task-specific" or path.stem.startswith("task-specific-")
)


def _load_yaml_file(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    assert isinstance(data, dict)
    return data


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_agent_config_yaml_parses(config_path: Path) -> None:
    data = _load_yaml_file(config_path)
    assert data


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_agent_config_declares_required_fields(config_path: Path) -> None:
    data = _load_yaml_file(config_path)
    missing = [field for field in REQUIRED_FIELDS if field not in data]
    assert not missing, (
        f"{config_path.name} is missing required fields: {missing}"
    )


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_tool_names_resolve_to_api_exports(config_path: Path) -> None:
    data = _load_yaml_file(config_path)
    for tool_name in data["tools"]:
        assert tool_name in API_MODULE.__all__, (
            f"{config_path.name}: tool '{tool_name}' is not exported by "
            "agentic_baseline.tools.api"
        )
        tool = getattr(API_MODULE, tool_name)
        assert isinstance(tool, BaseTool), (
            f"{config_path.name}: '{tool_name}' is not a BaseTool"
        )


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_agent_state_resolves_to_agent_states_class(config_path: Path) -> None:
    data = _load_yaml_file(config_path)
    state_name = data["agent_state"]
    assert hasattr(AGENT_STATES_MODULE, state_name), (
        f"{config_path.name}: agent_state '{state_name}' is not defined in "
        "agentic_baseline.agent_states"
    )
    state_cls = getattr(AGENT_STATES_MODULE, state_name)
    assert isinstance(state_cls, type)
    # langchain.agents.AgentState is a TypedDict, which does not support
    # issubclass checks, so compare the defining module instead.
    assert state_cls.__module__ == AGENT_STATES_MODULE.__name__


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_load_agent_config_loads_config(config_path: Path) -> None:
    config = load_agent_config(config_path.stem)
    raw = _load_yaml_file(config_path)

    assert isinstance(config, AgentConfig)
    assert config.name == config_path.stem
    assert config.model_provider
    assert config.model
    assert config.reasoning_effort is not None
    assert [tool.name for tool in config.tools] == raw["tools"]
    assert all(isinstance(tool, BaseTool) for tool in config.tools)
    assert isinstance(config.system_prompt_path, Path)
    assert config.agent_state is not None


@pytest.mark.parametrize("config_path", CONFIG_FILES, ids=lambda path: path.stem)
def test_response_format_resolves_to_provider_strategy(config_path: Path) -> None:
    config = load_agent_config(config_path.stem)
    raw_response_format = _load_yaml_file(config_path).get("response_format")

    if raw_response_format is None:
        assert config.response_format is None
    else:
        assert isinstance(config.response_format, ProviderStrategy)
        assert config.response_format.schema is not None


RESPONSE_FORMAT_EXPECTATIONS = (
    ("general-purpose-argument-analyst", ArgumentAnalysisResult),
    ("task-specific-argument-analyst", ArgumentAnalysisResult),
    ("general-purpose-argument-combiner", ArgumentAnalysisResult),
    ("task-specific-argument-combiner", ArgumentAnalysisResult),
    ("general-purpose-deduplicator", ArgumentAnalysisResult),
    ("task-specific-deduplicator", ArgumentAnalysisResult),
)


@pytest.mark.parametrize(
    "config_stem, expected_model",
    RESPONSE_FORMAT_EXPECTATIONS,
    ids=[stem for stem, _ in RESPONSE_FORMAT_EXPECTATIONS],
)
def test_response_format_resolves_to_expected_model(
    config_stem: str, expected_model: type
) -> None:
    config = load_agent_config(config_stem)
    assert isinstance(config.response_format, ProviderStrategy)
    assert config.response_format.schema is expected_model


def test_tool_bearing_agents_have_no_response_format() -> None:
    """Agents with tools must use tool-based output, not response_format."""
    for config_path in CONFIG_FILES:
        data = _load_yaml_file(config_path)
        if data["tools"]:
            assert data.get("response_format") is None, (
                f"{config_path.name} declares tools {data['tools']} but also "
                f"sets response_format={data.get('response_format')!r}; "
                "tool-bearing agents must save output via save_report/text."
            )


NO_TOOL_RESPONSE_FORMAT_CONFIGS = (
    "general-purpose-argument-analyst",
    "task-specific-argument-analyst",
    "general-purpose-argument-combiner",
    "task-specific-argument-combiner",
    "general-purpose-deduplicator",
    "task-specific-deduplicator",
)


@pytest.mark.parametrize(
    "config_stem",
    NO_TOOL_RESPONSE_FORMAT_CONFIGS,
)
def test_no_tool_agents_keep_response_format(config_stem: str) -> None:
    """Agents without tools keep their structured response_format."""
    data = _load_yaml_file(AGENT_CONFIGS_DIR / f"{config_stem}.yaml")
    assert data["tools"] == []
    assert data.get("response_format") == "ArgumentAnalysisResult"


def test_unknown_tool_name_raises() -> None:
    with pytest.raises(AttributeError):
        _resolve_tool_by_name("not_a_real_tool")


def test_unknown_agent_state_raises() -> None:
    with pytest.raises(AttributeError):
        _resolve_agent_state_by_name("NoSuchAgentState")


def test_unknown_response_format_raises() -> None:
    with pytest.raises(ImportError):
        _resolve_response_format_by_name("NoSuchResponseFormat")


def test_both_config_families_are_discovered() -> None:
    assert GENERAL_PURPOSE_FILES, "no general-purpose-* configs found"
    assert TASK_SPECIFIC_FILES, "no task-specific-* configs found"
    assert any(path.stem == "general-purpose" for path in GENERAL_PURPOSE_FILES)
    assert any(path.stem == "task-specific" for path in TASK_SPECIFIC_FILES)
