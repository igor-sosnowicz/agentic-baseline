import math
import time
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from agentic_baseline.monitoring.context import RunContext
from agentic_baseline.monitoring.events import EventLogger
from agentic_baseline.monitoring.pricing import (
    PRICING_SOURCE,
    PRICING_VERSION,
    calculate_cost,
)


def _scalarize_usage_value(value: Any) -> Any:
    """Ensure a usage value is a scalar (a number or None).

    Metadata from OpenRouter can contain lists or dicts where a token count
    is expected. Those cannot be used in arithmetic and are normalized to 0.
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return value


def _sanitize_usage(usage: dict) -> dict:
    """Return a copy of ``usage`` where every value is a scalar."""
    return {key: _scalarize_usage_value(value) for key, value in usage.items()}


def _sanitize_cost(value: Any) -> float | None:
    """Return a provider-reported cost as a finite, non-negative float.

    Unlike token counts, a malformed cost must not be coerced to ``0``: that
    would report a free call instead of an unknown one. Any value that is not
    a real number (strings, lists, booleans, NaN/infinity, negatives) is
    treated as absent.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None

    cost = float(value)
    if not math.isfinite(cost) or cost < 0:
        return None

    return cost


def _first_provider_cost(*sources: Any) -> float | None:
    """Return the first usable ``cost`` from candidate usage payloads."""
    for source in sources:
        if not isinstance(source, dict):
            continue

        cost = _sanitize_cost(source.get("cost"))
        if cost is not None:
            return cost

    return None


def _aggregate_cost_source(sources: set[str]) -> str:
    """Collapse per-call cost sources into a single run-level label."""
    if not sources:
        return "unknown"
    if sources == {"pricing_table"}:
        return "pricing_table"
    if sources == {"provider"}:
        return "provider"
    if sources == {"unknown"}:
        return "unknown"
    return "mixed"


def extract_usage(response: Any) -> dict:
    usage = {
        "input_tokens": None,
        "output_tokens": None,
        "total_tokens": None,
        "cache_read_tokens": None,
        "reasoning_tokens": None,
        "cost": None,
    }

    try:
        # ``response.generations`` may be missing or non-iterable on
        # malformed OpenRouter responses; both cases are handled here.
        for generation_list in getattr(response, "generations", []):
            for generation in generation_list:
                message = getattr(generation, "message", None)

                if message is None:
                    continue

                metadata = getattr(message, "usage_metadata", None)
                if not isinstance(metadata, dict):
                    metadata = {}

                response_metadata = getattr(message, "response_metadata", None)
                if not isinstance(response_metadata, dict):
                    response_metadata = {}

                token_usage = (
                    response_metadata.get("token_usage")
                    or response_metadata.get("usage")
                    or {}
                )
                if not isinstance(token_usage, dict):
                    token_usage = {}

                usage["input_tokens"] = (
                    metadata.get("input_tokens")
                    if metadata.get("input_tokens") is not None
                    else token_usage.get("prompt_tokens")
                )

                usage["output_tokens"] = (
                    metadata.get("output_tokens")
                    if metadata.get("output_tokens") is not None
                    else token_usage.get("completion_tokens")
                )

                usage["total_tokens"] = (
                    metadata.get("total_tokens")
                    if metadata.get("total_tokens") is not None
                    else token_usage.get("total_tokens")
                )

                input_details = metadata.get("input_token_details") or {}
                if not isinstance(input_details, dict):
                    input_details = {}

                output_details = metadata.get("output_token_details") or {}
                if not isinstance(output_details, dict):
                    output_details = {}

                usage["cache_read_tokens"] = (
                    input_details.get("cache_read")
                    or input_details.get("cache_read_tokens")
                    or token_usage.get("cached_tokens")
                )

                usage["reasoning_tokens"] = (
                    output_details.get("reasoning")
                    or output_details.get("reasoning_tokens")
                    or token_usage.get("reasoning_tokens")
                )

                usage["cost"] = _first_provider_cost(
                    response_metadata.get("usage"),
                    response_metadata.get("token_usage"),
                    metadata,
                )

                return _sanitize_usage(usage)
    except Exception:
        return _sanitize_usage(usage)

    return _sanitize_usage(usage)


class ExperimentCallbackHandler(BaseCallbackHandler):
    def __init__(
        self,
        context: RunContext,
        logger: EventLogger,
        agent_id: str,
        model_name: str
    ) -> None:
        self.context = context
        self.logger = logger
        self.agent_id = agent_id

        self.started = {}
        self.model_names = {}
        self.tool_names = {}

        self.model_calls = 0
        self.tool_calls = 0

        self.model_name = (
            model_name[0] if isinstance(model_name, list) else model_name
        )
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cache_tokens = 0
        self.total_reasoning_tokens = 0

        self.known_input_tokens = 0
        self.known_output_tokens = 0
        self.known_cache_tokens = 0
        self.known_reasoning_tokens = 0

        self.total_cost_usd = 0.0
        self.cost_is_complete = True

        # Per-model cost attribution and cost provenance.
        self.cost_by_model: dict[str, float] = {}
        self.cost_sources: set[str] = set()
        self.pricing_version = PRICING_VERSION
        self.pricing_source = PRICING_SOURCE

    def on_llm_start(
        self,
        serialized: dict | None,
        prompts: list[str],
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        self.model_calls += 1
        self.started[run_id] = time.perf_counter_ns()

        self.logger.log(
            "model_start",
            run_id=self.context.run_id,
            trace_id=self.context.trace_id,
            agent_id=self.agent_id,
            callback_run_id=str(run_id),
            parent_run_id=str(parent_run_id) if parent_run_id else None,
            model=(serialized or {}).get("name"),
            prompts=prompts,
        )

    def on_llm_end(
        self,
        response: Any,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        try:
            start = self.started.pop(run_id, None)

            duration_ms = (
                (time.perf_counter_ns() - start) / 1_000_000
                if start is not None
                else None
            )

            usage, cost, cost_source = self.record_usage(response)

            self.logger.log(
                "model_end",
                run_id=self.context.run_id,
                trace_id=self.context.trace_id,
                agent_id=self.agent_id,
                callback_run_id=str(run_id),
                parent_run_id=(
                    str(parent_run_id) if parent_run_id else None
                ),
                model=self.model_name,
                usage=usage,
                cost=cost,
                cost_source=cost_source,
                generations=str(response.generations),
                duration_ms=duration_ms,
            )
        except Exception as exc:
            self._log_model_error(run_id, exc, parent_run_id)
            return

    def on_llm_error(
        self,
        error: Exception,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        try:
            start = self.started.pop(run_id, None)

            self.logger.log(
                "model_error",
                run_id=self.context.run_id,
                agent_id=self.agent_id,
                callback_run_id=str(run_id),
                parent_run_id=str(parent_run_id) if parent_run_id else None,
                error_type=type(error).__name__,
                error=str(error),
                duration_ms=(
                    (time.perf_counter_ns() - start) / 1_000_000
                    if start is not None
                    else None
                ),
            )
        except Exception as exc:
            self._log_model_error(run_id, exc, parent_run_id)
            return

    def _log_model_error(
        self,
        run_id: Any,
        exc: Exception,
        parent_run_id: Any = None,
    ) -> None:
        """Best-effort logging of an internal failure; never raises."""
        try:
            self.logger.log(
                "model_error",
                run_id=self.context.run_id,
                agent_id=self.agent_id,
                callback_run_id=str(run_id),
                parent_run_id=str(parent_run_id) if parent_run_id else None,
                error_type=type(exc).__name__,
                error=str(exc),
            )
        except Exception:
            pass

    def on_tool_start(
        self,
        serialized: dict | None,
        input_str: str,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        self.tool_calls += 1
        self.started[run_id] = time.perf_counter_ns()

        tool_name = (serialized or {}).get("name", "unknown")

        self.logger.log(
            "tool_start",
            run_id=self.context.run_id,
            trace_id=self.context.trace_id,
            agent_id=self.agent_id,
            callback_run_id=str(run_id),
            parent_run_id=str(parent_run_id) if parent_run_id else None,
            tool_name=tool_name,
            arguments=input_str,
        )

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        start = self.started.pop(run_id, None)

        self.logger.log(
            "tool_end",
            run_id=self.context.run_id,
            agent_id=self.agent_id,
            callback_run_id=str(run_id),
            output=str(output),
            duration_ms=(
                (time.perf_counter_ns() - start) / 1_000_000
                if start is not None
                else None
            ),
        )

    def on_tool_error(
        self,
        error: Exception,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        start = self.started.pop(run_id, None)

        self.logger.log(
            "tool_error",
            run_id=self.context.run_id,
            agent_id=self.agent_id,
            callback_run_id=str(run_id),
            error_type=type(error).__name__,
            error=str(error),
            duration_ms=(
                (time.perf_counter_ns() - start) / 1_000_000
                if start is not None
                else None
            ),
        )
    # for test purposes
    def on_chat_model_start(
        self,
        serialized: dict | None,
        messages: list,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs,
    ) -> None:
        self.model_calls += 1
        self.started[run_id] = time.perf_counter_ns()

        self.logger.log(
            "model_start",
            run_id=self.context.run_id,
            trace_id=self.context.trace_id,
            agent_id=self.agent_id,
            callback_run_id=str(run_id),
            parent_run_id=(
                str(parent_run_id)
                if parent_run_id
                else None
            ),
            model=(serialized or {}).get("name"),
            messages=str(messages),
        )

    def record_usage(self, response: Any) -> tuple[dict, float | None]:
        try:
            usage = extract_usage(response)

            input_tokens = usage["input_tokens"]
            output_tokens = usage["output_tokens"]
            cache_tokens = usage["cache_read_tokens"]
            reasoning_tokens = usage["reasoning_tokens"]

            if input_tokens is not None:
                self.total_input_tokens += input_tokens
                self.known_input_tokens += 1

            if output_tokens is not None:
                self.total_output_tokens += output_tokens
                self.known_output_tokens += 1

            if cache_tokens is not None:
                self.total_cache_tokens += cache_tokens
                self.known_cache_tokens += 1

            if reasoning_tokens is not None:
                self.total_reasoning_tokens += reasoning_tokens
                self.known_reasoning_tokens += 1

            cost = calculate_cost(
                usage=usage,
                model=self.model_name,
            )
            # Paid list prices are authoritative: cost a run at paid rates even
            # if the actual call was free / promotional.
            cost_source: str | None = (
                "pricing_table" if cost is not None else None
            )

            if cost is None:
                # Fall back to the provider-reported cost only when paid
                # prices are unavailable for this model. Treat a provider
                # cost of 0.0 as unknown: providers often report 0 when they
                # don't actually know the cost, and we never trust $0.00.
                provider_cost = _sanitize_cost(usage.get("cost"))
                if provider_cost is not None and provider_cost > 0:
                    cost = provider_cost
                    cost_source = "provider"
                else:
                    cost_source = "unknown"
                    self.cost_is_complete = False

            if cost is not None:
                self.total_cost_usd += cost
                model_key = self.model_name or "unknown"
                self.cost_by_model[model_key] = (
                    self.cost_by_model.get(model_key, 0.0) + cost
                )

            # Record the provenance of every call, priced or not, so the
            # run-level cost_source reflects whether any call was unpriceable.
            if cost_source is not None:
                self.cost_sources.add(cost_source)

            # Stamp the authoritative cost onto the usage payload so events
            # and callers see the cost actually used for totals.
            usage["cost"] = cost

            return usage, cost, cost_source
        except Exception:
            # Never let metric processing crash the callback.
            return (
                {
                    "input_tokens": None,
                    "output_tokens": None,
                    "total_tokens": None,
                    "cache_read_tokens": None,
                    "reasoning_tokens": None,
                    "cost": None,
                },
                None,
            )

    def get_metrics(self) -> dict:
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,

            "input_tokens": (
                self.total_input_tokens
                if self.known_input_tokens == self.model_calls
                else None
            ),

            "output_tokens": (
                self.total_output_tokens
                if self.known_output_tokens == self.model_calls
                else None
            ),

            "cache_read_tokens": (
                self.total_cache_tokens
                if self.known_cache_tokens == self.model_calls
                else None
            ),

            "reasoning_tokens": (
                self.total_reasoning_tokens
                if self.known_reasoning_tokens == self.model_calls
                else None
            ),

            "total_cost_usd": (
                self.total_cost_usd
                if self.cost_is_complete and self.model_calls > 0
                else None
            ),
            "cost_complete": self.cost_is_complete,
            "cost_source": _aggregate_cost_source(self.cost_sources),
            "cost_by_model": self.cost_by_model,
            "pricing_version": self.pricing_version,
            "pricing_source": self.pricing_source,
        }