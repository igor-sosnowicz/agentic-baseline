import importlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import yaml
from dotenv import load_dotenv
from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import (
    InputAgentState,
    ModelRequest,
    ModelResponse,
    OutputAgentState,
)
from langchain.agents.structured_output import ProviderStrategy
from langchain.tools import BaseTool
from langchain_core.messages import ToolMessage
from langchain_core.runnables import Runnable, RunnableBinding
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openrouter import ChatOpenRouter
from langgraph.graph.state import CompiledStateGraph
from loguru import logger
from pydantic import BaseModel

from agentic_baseline.constants import AGENTS_CONFIGURATION_DIRECTORY, PROJECT_ROOT
from agentic_baseline.data_types import AgentConfig
from agentic_baseline.monitoring.callbacks import (
    ExperimentCallbackHandler,
)
from agentic_baseline.monitoring.context import RunContext
from agentic_baseline.monitoring.events import EventLogger

load_dotenv()


class _ToolChoiceBinding(RunnableBinding):
    """Model binding that keeps ``tool_choice`` when tools are rebound.

    ``create_agent`` always calls ``bind_tools`` again on the model it is given.
    ``RunnableBinding.__getattr__`` forwards that call straight to the wrapped
    model, which silently drops kwargs bound earlier -- including
    ``tool_choice``. This subclass merges the original kwargs back in so the
    configured tool choice actually reaches the provider.
    """

    def bind_tools(
        self,
        tools: Sequence[Any],
        **kwargs: Any,
    ) -> Runnable:
        # ``create_agent`` passes an explicit ``tool_choice=None`` in some
        # code paths; do not let that clear the configured value.
        overrides = {key: value for key, value in kwargs.items() if value is not None}
        bound_kwargs = {**self.kwargs, **overrides}
        bound_kwargs.pop("tools", None)
        return self.bound.bind_tools(tools, **bound_kwargs)


class _ForceFirstToolCallMiddleware(AgentMiddleware):
    """Force the first model call to use a tool, then release the constraint.

    Applying ``tool_choice="required"`` to every model call would prevent the
    agent from ever emitting its final (structured) answer, so the constraint
    is applied only until the conversation contains a tool result.

    When ``first_tool`` is set, the first model call is additionally pinned to
    that exact tool via a function-shaped ``tool_choice``. After the first
    :class:`ToolMessage` the constraint is released entirely (no forced tool
    call, including the configured ``tool_choice``), so the agent can produce a
    final answer.
    """

    def __init__(
        self,
        tool_choice: str | None = None,
        first_tool: str | None = None,
    ) -> None:
        super().__init__()
        self.tool_choice = tool_choice
        self.first_tool = first_tool

    def _force_tool_choice(self, request: ModelRequest) -> ModelRequest:
        has_tool_result = any(
            isinstance(message, ToolMessage) for message in request.messages
        )
        if has_tool_result:
            return request

        if self.first_tool is not None:
            tool_choice: Any = {
                "type": "function",
                "function": {"name": self.first_tool},
            }
        elif self.tool_choice is not None:
            tool_choice = self.tool_choice
        else:
            return request

        return request.override(
            model=_ToolChoiceBinding(  # type: ignore[arg-type]
                bound=request.model,
                kwargs={"tool_choice": tool_choice},
                config={},
            )
        )

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Any,
    ) -> ModelResponse:
        return handler(self._force_tool_choice(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Any,
    ) -> ModelResponse:
        return await handler(self._force_tool_choice(request))


async def build_agent(
    agent_config: AgentConfig | str,
    *,
    middleware_extra: list[AgentMiddleware] | None = None,
) -> CompiledStateGraph[
    AgentState[BaseModel],
    None,
    InputAgentState,
    OutputAgentState[BaseModel],
]:
    """
    Build an agent.

    Args:
        agent_config (AgentConfig | str): Either a agent configuration DTO or
            filename of agent configuration without a file extension (e.g. ".yaml").
        middleware_extra: Additional middleware appended after the built-in
            force-first-tool middleware. Used by the low-level workflow to
            install runaway-loop guards on delegated subagents.

    Returns:
        CompiledStateGraph: An AI agent constructed according to the configuration.
    """
    if isinstance(agent_config, str):
        agent_config = load_agent_config(
            config_filename=agent_config
        )

    reasoning = (
        {"effort": agent_config.reasoning_effort}
        if agent_config.reasoning_effort is not None
        else None
    )

    tools = agent_config.tools

    for tool in tools:
        logger.info("Available tool: {}", tool.name)

    last_error: Exception | None = None
    for provider, model_name in zip(
        agent_config.model_provider, agent_config.model
    ):
        try:
            model = _build_chat_model(
                provider=provider,
                model_name=model_name,
            )
            middleware = (
                [
                    _ForceFirstToolCallMiddleware(
                        tool_choice=agent_config.tool_choice,
                        first_tool=agent_config.first_tool,
                    )
                ]
                if (agent_config.tool_choice or agent_config.first_tool) and tools
                else []
            )
            middleware = [*middleware, *(middleware_extra or [])]
            return create_agent(
                model=model,
                tools=tools,
                middleware=middleware,
                state_schema=agent_config.agent_state,
                system_prompt=agent_config.get_system_prompt(),
                response_format=agent_config.response_format,
            )
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Failed to build agent with provider={} and model={}: {}",
                provider,
                model_name,
                exc,
            )

    if last_error is not None:
        raise last_error
    raise ValueError(
        "No model provider/model pairs configured for agent fallback chain."
    )

def _build_chat_model(
    provider: str,
    model_name: str,
) -> ChatGoogleGenerativeAI | ChatOpenRouter:
    provider_lower = provider.lower()

    if provider_lower == "google":
        return ChatGoogleGenerativeAI(
            model=model_name,
            temperature=0,
        )

    if provider_lower == "openrouter":
        return ChatOpenRouter(
            model=model_name,
            temperature=0,
        )

    raise ValueError(f"Unsupported model provider: {provider}")

def load_agent_config(config_filename: str) -> AgentConfig:

    with open(AGENTS_CONFIGURATION_DIRECTORY / f"{config_filename}.yaml") as file:
        data = yaml.safe_load(file)

        prompt_path = data.get("system_prompt_path")
        if prompt_path:
            p = Path(prompt_path)
            if not p.is_absolute():
                data["system_prompt_path"] = PROJECT_ROOT / p

        data["tools"] = [
            _resolve_tool_by_name(tool_name) for tool_name in data["tools"]
        ]
        data["agent_state"] = _resolve_agent_state_by_name(data["agent_state"])
        data["response_format"] = _resolve_response_format_by_name(
            data.get("response_format")
        )

        return AgentConfig(**data)


def _load_from_module(
    module_name: str,
    name: str,
    entity_kind: str,
    expected_type: type | None = None,
) -> object:
    """Load an attribute by name from a module, optionally validating its type."""
    try:
        module = importlib.import_module(module_name)
        attr = getattr(module, name)
        if expected_type is not None and not isinstance(attr, expected_type):
            raise TypeError(f"{name} is not a {entity_kind}.")
        return attr
    except ImportError:
        raise ImportError(f"Module '{module_name}' not found.")
    except AttributeError:
        raise AttributeError(
            f"{entity_kind} '{name}' not found in module '{module_name}'."
        )


def _resolve_agent_state_by_name(agent_state_name: str) -> type[AgentState]:
    return cast(
        "type[AgentState]",
        _load_from_module(
            module_name="agentic_baseline.agent_states",
            name=agent_state_name,
            entity_kind="class",
            expected_type=type,
        ),
    )


def _resolve_tool_by_name(tool_name: str) -> BaseTool:
    return cast(
        "BaseTool",
        _load_from_module(
            module_name="agentic_baseline.tools.api",
            name=tool_name,
            entity_kind="tool",
            expected_type=BaseTool,
        ),
    )


def _resolve_response_format_by_name(
    response_format_name: str | None,
) -> ProviderStrategy[BaseModel] | None:
    """Resolve a response_format class name written in a YAML config.

    The value in a YAML agent config is a bare class name (e.g. ``Report``).
    It is looked up across candidate modules and wrapped in a
    ``ProviderStrategy`` so it can be passed to ``create_agent`` as the
    ``response_format`` argument.
    """
    if response_format_name is None:
        return None

    candidate_modules = [
        "agentic_baseline.data_types",
        "agentic_baseline.reporting.schemas",
    ]

    last_error: Exception | None = None
    for module_name in candidate_modules:
        try:
            model_class = _load_from_module(
                module_name=module_name,
                name=response_format_name,
                entity_kind="response format model class",
                expected_type=type,
            )
        except (ImportError, AttributeError) as exc:
            last_error = exc
            continue
        return ProviderStrategy(model_class)

    raise ImportError(
        f"Response format model class '{response_format_name}' was not found "
        f"in any of the candidate modules: {candidate_modules}. "
        f"Last error: {last_error}"
    )
