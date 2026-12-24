"""Experiment orchestrator for the Contradictor benchmark suite.

Runs all six experiment variants (``general``/``task`` task framing ×
``none``/``high``/``low`` decomposition) across decomposition levels, with
reproducibility controls (seeded runs, config hashing, ``temperature=0``
enforcement, environment fingerprints) and metrics aggregation into per-variant
and suite-level comparison reports.

All entry points are :keyword:`async` and compose the existing monitoring,
config, agent, and workflow modules without modifying them:

* :func:`run_decomposition_workflow` — one execution of one variant
  (``RunRecord``).
* :func:`run_experiment_variant`` — ``N`` runs of one variant
  (``VariantResult``).
* :func:`run_experiment_suite` — the full variant matrix plus an optional
  comparison report (``SuiteResult``).

Artifact layout (under ``PROJECT_ROOT / "data" / "experiments"``)::

    <variant>/                          # experiment_id = variant name
        runs_manifest.json              # run_index -> run_id / output_dir / seed / config_hash / status
        latest -> run_<run_id>/         # pointer to the most recent completed run
        run_<run_id>/                   # from RunContext.create
            events.jsonl                # EventLogger (experiment_start/end/error, model/tool events)
            result.json                 # experiment result (answer / final_report)
            metrics.json                # durations + aggregated metrics + config_hash + seed + status
            reproducibility.json        # seed, base_seed, run_index, config_hash, temperature
            environment.json            # Python + package versions
    suites/
        run_<suite_id>/
            suite_manifest.json         # per-variant run refs, base_seed, num_runs, metric provenance
            comparison.json             # mean/std per variant per metric (when compare=True)
            comparison.md               # human-readable comparison report
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import random
import re
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import AIMessage
from loguru import logger

from agentic_baseline.agents import build_agent, load_agent_config
from agentic_baseline.config.loader import get_experiment
from agentic_baseline.config.schemas import DecompositionLevel
from agentic_baseline.constants import PROJECT_ROOT
from agentic_baseline.evaluation import (
    MetricMatchMode,
    evaluate_report,
    evaluation_provenance,
    load_golden_dataset,
    metrics_as_flat_dict,
)
from agentic_baseline.experiments.compare import (
    DIAGNOSTIC_NAMES,
    QUALITY_METRIC_NAMES,
    build_suite_comparison,
    write_comparison_report,
)
from agentic_baseline.experiments.reproducibility import (
    capture_environment_fingerprint,
    compute_config_hash,
    derive_seed,
    enforce_temperature_zero,
    setup_reproducibility,
    write_reproducibility_artifacts,
)
from agentic_baseline.experiments.schemas import (
    RunRecord,
    SuiteResult,
    VariantResult,
    VariantSpec,
)
from agentic_baseline.monitoring.callbacks import (
    ExperimentCallbackHandler,
    _aggregate_cost_source,
)
from agentic_baseline.monitoring.context import RunContext
from agentic_baseline.monitoring.events import EventLogger
from agentic_baseline.monitoring.pricing import PRICING_SOURCE, PRICING_VERSION
from agentic_baseline.monitoring.storage import save_json
from agentic_baseline.reporting.schemas import Report
from agentic_baseline.workflow.delegation import RECURSION_LIMIT
from agentic_baseline.workflow.high_level import build_high_level_workflow
from agentic_baseline.workflow.low_level import build_low_level_workflow

#: Static registry of the six Contradictor benchmark variants.
#:
#: Each variant combines a task framing (``general`` / ``task``) with a
#: decomposition level (``none`` / ``high`` / ``low``) and names the agent
#: configs, experiment (``config/experiments.yaml`` key), and subagent map
#: used to build its topology.
VARIANT_REGISTRY: dict[str, VariantSpec] = {
    "general-baseline": VariantSpec(
        name="general-baseline",
        description="Single general-purpose agent with no task decomposition; serves as the reference baseline.",
        task_framing="general",
        decomposition=DecompositionLevel.NONE,
        agent_configs=["general-purpose"],
        experiment_name="baseline",
        subagents={},
    ),
    "specific-baseline": VariantSpec(
        name="specific-baseline",
        description="Single task-specific agent with a custom prompt and no task decomposition.",
        task_framing="task",
        decomposition=DecompositionLevel.NONE,
        agent_configs=["task-specific"],
        experiment_name="baseline",
        subagents={},
    ),
    "general-high-level": VariantSpec(
        name="general-high-level",
        description="Three general-purpose agents: argument finder, argument analyst, and finaliser; no delegation to specialised subagents.",
        task_framing="general",
        decomposition=DecompositionLevel.HIGH,
        agent_configs=[
            "general-purpose-argument-finder",
            "general-purpose-argument-analyst",
            "general-purpose-finaliser",
        ],
        experiment_name="high_level",
        subagents={},
    ),
    "specific-high-level": VariantSpec(
        name="specific-high-level",
        description="Three task-specific agents: argument finder, argument analyst, and finaliser; no delegation to specialised subagents.",
        task_framing="task",
        decomposition=DecompositionLevel.HIGH,
        agent_configs=[
            "task-specific-argument-finder",
            "task-specific-argument-analyst",
            "task-specific-finaliser",
        ],
        experiment_name="high_level",
        subagents={},
    ),
    "general-low-level": VariantSpec(
        name="general-low-level",
        description="Three general-purpose agents, each delegating to specialised subagents: claim finder, evidence matcher, argument combiner, stylist, framer, and deduplicator.",
        task_framing="general",
        decomposition=DecompositionLevel.LOW,
        agent_configs=[
            "general-purpose-argument-finder",
            "general-purpose-argument-analyst",
            "general-purpose-finaliser",
        ],
        experiment_name="low_level",
        subagents={
            "general-purpose-argument-finder": [
                "general-purpose-claim-finder",
                "general-purpose-evidence-matcher",
                "general-purpose-argument-combiner",
            ],
            "general-purpose-argument-analyst": [
                "general-purpose-stylist",
                "general-purpose-framer",
            ],
            "general-purpose-finaliser": [
                "general-purpose-stylist",
                "general-purpose-deduplicator",
            ],
        },
    ),
    "specific-low-level": VariantSpec(
        name="specific-low-level",
        description="Three task-specific agents, each delegating to specialised subagents: claim finder, evidence matcher, argument combiner, stylist, framer, and deduplicator.",
        task_framing="task",
        decomposition=DecompositionLevel.LOW,
        agent_configs=[
            "task-specific-argument-finder",
            "task-specific-argument-analyst",
            "task-specific-finaliser",
        ],
        experiment_name="low_level",
        subagents={
            "task-specific-argument-finder": [
                "task-specific-claim-finder",
                "task-specific-evidence-matcher",
                "task-specific-argument-combiner",
            ],
            "task-specific-argument-analyst": [
                "task-specific-stylist",
                "task-specific-framer",
            ],
            "task-specific-finaliser": [
                "task-specific-stylist",
                "task-specific-deduplicator",
            ],
        },
    ),
}

_VARIANT_NAMES = ", ".join(sorted(VARIANT_REGISTRY))

#: Default Contradictor annotations used for benchmark quality metrics.
DEFAULT_GOLDEN_DATASET_PATH: Path = (
    PROJECT_ROOT / "data" / "golden_dataset" / "argument-annotations.json"
)


def _resolve_golden_dataset_path(
    golden_dataset_path: Path | str | None,
) -> Path:
    """Return the configured golden dataset path, or the project default."""
    if golden_dataset_path is None:
        return DEFAULT_GOLDEN_DATASET_PATH
    return Path(golden_dataset_path)


def _evaluate_saved_report(
    report_path: Path | str | None,
    golden_dataset_path: Path | str | None = None,
    match_mode: str = "fuzzy",
) -> dict[str, Any]:
    """Best-effort benchmark evaluation of a persisted report.

    Returns a flat mapping containing ``benchmark_status`` plus, when the
    evaluation succeeds, the seven quality metrics, the six diagnostic counts,
    and provenance (``benchmark_match_mode`` / ``golden_dataset_version``).
    Never raises: a missing report or golden dataset is reported through
    ``benchmark_status`` so that experiment runs are never failed by metrics.
    """
    if not report_path:
        return {"benchmark_status": "report_unavailable"}

    report_file = Path(report_path)
    if not report_file.is_file():
        return {"benchmark_status": "report_unavailable"}

    resolved_golden_path = _resolve_golden_dataset_path(golden_dataset_path)
    try:
        golden = load_golden_dataset(resolved_golden_path)
    except Exception as error:  # noqa: BLE001 - metrics are best-effort
        logger.warning(
            "Benchmark golden dataset unavailable at {}: {}",
            resolved_golden_path,
            error,
        )
        return {
            "benchmark_status": "golden_dataset_unavailable",
            "benchmark_error": str(error),
        }

    try:
        report_data = json.loads(report_file.read_text(encoding="utf-8"))
    except Exception as error:  # noqa: BLE001 - unreadable report
        logger.warning(
            "Benchmark report unavailable at {}: {}", report_file, error
        )
        return {
            "benchmark_status": "report_unavailable",
            "benchmark_error": str(error),
        }

    # Validate the persisted JSON against the report schema before scoring it:
    # ``evaluate_report`` is permissive about missing fields and would score a
    # malformed report as zero instead of flagging it.
    try:
        Report.model_validate(report_data)
    except Exception as error:  # noqa: BLE001 - invalid reports are reported
        logger.warning(
            "Benchmark report at {} is invalid: {}", report_file, error
        )
        return {
            "benchmark_status": "report_invalid",
            "benchmark_error": str(error),
        }

    try:
        evaluation = evaluate_report(report_data, golden, match_mode)
    except Exception as error:  # noqa: BLE001 - metrics are best-effort
        logger.warning(
            "Benchmark evaluation failed for {}: {}", report_file, error
        )
        return {
            "benchmark_status": "evaluation_failed",
            "benchmark_error": str(error),
        }

    return {
        "benchmark_status": "evaluated",
        **metrics_as_flat_dict(evaluation),
        **evaluation.diagnostics.model_dump(),
        **evaluation_provenance(evaluation),
    }


def _benchmark_metrics_for_result(benchmark_data: dict[str, Any]) -> dict[str, Any]:
    """Return nested ``benchmark_metrics`` (quality metrics + diagnostics)."""
    return {
        **{
            name: benchmark_data[name]
            for name in QUALITY_METRIC_NAMES
        },
        **{
            name: benchmark_data[name]
            for name in DIAGNOSTIC_NAMES
        },
    }


def _merge_benchmark_metrics(
    target: dict[str, Any], benchmark_data: dict[str, Any]
) -> None:
    """Merge flat benchmark fields and status into a metrics mapping."""
    target["benchmark_status"] = benchmark_data.get(
        "benchmark_status", "report_unavailable"
    )
    if benchmark_data.get("benchmark_status") != "evaluated":
        if "benchmark_error" in benchmark_data:
            target["benchmark_error"] = benchmark_data["benchmark_error"]
        return

    for name in QUALITY_METRIC_NAMES:
        target[name] = benchmark_data[name]
    for name in DIAGNOSTIC_NAMES:
        target[name] = benchmark_data[name]
    target["benchmark_match_mode"] = benchmark_data["benchmark_match_mode"]
    target["golden_dataset_version"] = benchmark_data[
        "golden_dataset_version"
    ]


def _extract_final_answer(response: dict) -> Any:
    """Return the content of the last AI message without tool calls.

    Mirrors the extraction used by :func:`agentic_baseline.experiments.runner.run_baseline`
    for single-agent baseline runs.
    """
    messages = response.get("messages", [])
    for message in reversed(messages):
        if isinstance(message, AIMessage) and not message.tool_calls:
            return message.content
    return None


def _derive_instance_id(task: str) -> str:
    """Derive a stable instance id from the task when none is supplied."""
    return hashlib.sha256(task.encode("utf-8")).hexdigest()[:16]


_REPORT_ID_PATTERN = re.compile(r"""['"]report_id['"]\s*:\s*['"]([^'"]+)['"]""")
_REPORT_PATH_PATTERN = re.compile(r"""['"]file_path['"]\s*:\s*['"]([^'"]+)['"]""")


def _parse_tool_output(output: Any) -> dict | None:
    """Parse a ``tool_end`` output into a dict, if possible.

    ``EventLogger`` records tool outputs as strings, so the ``save_report``
    result may arrive either as JSON or as a Python ``repr`` of the returned
    dict (``str(output)`` in the callback handler). Both forms are accepted.
    """
    if isinstance(output, dict):
        return output
    if not isinstance(output, str):
        return None
    text = output.strip()
    if not text:
        return None
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
        except (ValueError, SyntaxError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _extract_saved_report(events_path: Path) -> dict[str, str | None] | None:
    """Return the last report saved by the ``save_report`` tool in ``events_path``.

    Only ``tool_end`` events for the ``save_report`` tool are considered. The
    callback logger records ``tool_name`` on ``tool_start`` events but not on
    ``tool_end``, so the two are correlated by ``callback_run_id``; an explicit
    ``tool_name`` on the ``tool_end`` event is also honoured.

    Returns ``{"report_id": ..., "report_path": ...}`` for the last matching
    event (later calls win), or ``None`` when no report was saved, the file does
    not exist, or the event stream is malformed.
    """
    events_path = Path(events_path)
    if not events_path.is_file():
        return None

    saved_report: dict[str, str | None] | None = None
    tool_names_by_run: dict[str, str] = {}

    with events_path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue

            callback_run_id = event.get("callback_run_id")
            if event.get("event_type") == "tool_start":
                if callback_run_id is not None:
                    tool_names_by_run[str(callback_run_id)] = str(
                        event.get("tool_name") or ""
                    )
                continue

            if event.get("event_type") != "tool_end":
                continue

            tool_name = event.get("tool_name")
            if tool_name is None and callback_run_id is not None:
                tool_name = tool_names_by_run.get(str(callback_run_id))
            if tool_name != "save_report":
                continue

            output = event.get("output")
            payload = _parse_tool_output(output)

            report_id: Any = None
            file_path: Any = None
            if payload is not None:
                report_id = payload.get("report_id")
                file_path = payload.get("file_path")
            elif isinstance(output, str):
                # Fallback for wrapped/stringified outputs (e.g. ToolMessage).
                report_id_match = _REPORT_ID_PATTERN.search(output)
                if report_id_match is not None:
                    report_id = report_id_match.group(1)
                    path_match = _REPORT_PATH_PATTERN.search(output)
                    if path_match is not None:
                        file_path = path_match.group(1)

            if not report_id:
                continue

            saved_report = {
                "report_id": str(report_id),
                "report_path": str(file_path) if file_path else None,
            }

    return saved_report


def _validate_report_content(
    report_path: str | Path | None,
) -> tuple[bool, str | None]:
    """Check that a persisted report contains at least one argument.

    A run that saved a syntactically valid but empty report must not be
    recorded as ``ok``. "Empty" means zero arguments; a report with arguments
    but no relations is valid for the benchmark. Returns ``(False, reason)``
    for a missing/unreadable file or an empty ``arguments`` list, and
    ``(True, None)`` otherwise.
    """
    if not report_path:
        return False, "Report file is missing or unreadable."
    try:
        data = json.loads(Path(report_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False, "Report file is missing or unreadable."

    if not isinstance(data, dict):
        return False, "Report file is missing or unreadable."
    if not data.get("arguments"):
        return False, "Report contains no arguments."
    return True, None


def _node_error_policy(errors: list[Any]) -> tuple[str, str] | None:
    """Return the failure classification for a workflow's ``errors`` channel.

    ``errors`` carries only exceptions caught by workflow nodes; a normal
    agent answer must never be written there. When any node failed, the run is
    a ``NodeError``. Returns ``None`` when the channel is empty (success).
    """
    messages = [str(item) for item in errors]
    if not messages:
        return None
    return "NodeError", "; ".join(messages)


def _aggregate_metrics_from_events(events_path: Path) -> dict:
    """Read ``events.jsonl`` and aggregate ``model_end``/``tool_end`` events.

    Sums ``model_end`` events (``model_calls`` plus input/output/cache/reasoning
    tokens and cost) and ``tool_end`` events (``tool_calls``). Returns a dict in
    the same shape as :meth:`ExperimentCallbackHandler.get_metrics()` so
    multi-agent runs (one handler per agent node) produce a run-level record
    comparable to a single-agent run.

    Aggregation is best-effort: malformed events or non-numeric usage values
    are ignored (treated as unknown) and never raise, so a completed graph run
    is never failed by metric collection.
    """
    events_path = Path(events_path)

    model_calls = 0
    tool_calls = 0
    total_input_tokens = 0
    total_output_tokens = 0
    total_cache_tokens = 0
    total_reasoning_tokens = 0
    total_cost_usd = 0.0
    input_known = 0
    output_known = 0
    cache_known = 0
    reasoning_known = 0
    cost_complete = True
    cost_by_model: dict[str, float] = {}
    cost_sources: set[str] = set()

    empty = {
        "model_calls": 0,
        "tool_calls": 0,
        "input_tokens": None,
        "output_tokens": None,
        "cache_read_tokens": None,
        "reasoning_tokens": None,
        "total_cost_usd": None,
        "cost_complete": False,
        "cost_source": "unknown",
        "cost_by_model": {},
        "pricing_version": PRICING_VERSION,
        "pricing_source": PRICING_SOURCE,
    }

    if not events_path.is_file():
        return empty

    def _number(value: Any) -> int | float | None:
        """Return ``value`` when it is a real number (not bool), else None."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return value

    try:
        with events_path.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(event, dict):
                    continue
                event_type = event.get("event_type")
                if event_type == "model_end":
                    model_calls += 1
                    usage = event.get("usage")
                    if not isinstance(usage, dict):
                        usage = {}
                    input_tokens = _number(usage.get("input_tokens"))
                    if input_tokens is not None:
                        total_input_tokens += input_tokens
                        input_known += 1
                    output_tokens = _number(usage.get("output_tokens"))
                    if output_tokens is not None:
                        total_output_tokens += output_tokens
                        output_known += 1
                    cache_tokens = _number(usage.get("cache_read_tokens"))
                    if cache_tokens is not None:
                        total_cache_tokens += cache_tokens
                        cache_known += 1
                    reasoning_tokens = _number(usage.get("reasoning_tokens"))
                    if reasoning_tokens is not None:
                        total_reasoning_tokens += reasoning_tokens
                        reasoning_known += 1
                    cost = _number(event.get("cost"))
                    if cost is None:
                        cost_complete = False
                    else:
                        total_cost_usd += cost
                        model = event.get("model") or "unknown"
                        cost_by_model[model] = (
                            cost_by_model.get(model, 0.0) + cost
                        )
                    cost_source = event.get("cost_source")
                    if isinstance(cost_source, str):
                        cost_sources.add(cost_source)
                elif event_type == "tool_end":
                    tool_calls += 1
    except OSError:
        return empty

    if model_calls == 0:
        empty["tool_calls"] = tool_calls
        return empty

    return {
        "model_calls": model_calls,
        "tool_calls": tool_calls,
        "input_tokens": total_input_tokens if input_known == model_calls else None,
        "output_tokens": total_output_tokens if output_known == model_calls else None,
        "cache_read_tokens": total_cache_tokens if cache_known == model_calls else None,
        "reasoning_tokens": total_reasoning_tokens if reasoning_known == model_calls else None,
        "total_cost_usd": total_cost_usd if cost_complete else None,
        "cost_complete": cost_complete and model_calls > 0,
        "cost_source": _aggregate_cost_source(cost_sources),
        "cost_by_model": cost_by_model,
        "pricing_version": PRICING_VERSION,
        "pricing_source": PRICING_SOURCE,
    }


async def run_decomposition_workflow(
    *,
    task: str,
    instance_id: str | None = None,
    variant: str,
    run_index: int,
    seed: int,
    base_seed: int | None = None,
    golden_dataset_path: Path | str | None = None,
    metric_match_mode: str = "fuzzy",
) -> RunRecord:
    """Run a single execution of one experiment variant.

    Steps:

    1. Resolve and validate the :class:`VariantSpec` against
       :func:`agentic_baseline.config.loader.get_experiment`.
    2. :func:`setup_reproducibility(seed)`.
    3. :func:`RunContext.create` (experiment_id = variant).
    4. :class:`EventLogger` on ``events.jsonl``; log ``experiment_start``.
    5. :func:`enforce_temperature_zero` over the variant's agent configs.
    6. Compute :func:`compute_config_hash` over agent configs, system-prompt
       contents, and the experiment config dict.
    7. Build and invoke the agent topology:

       * ``NONE``: single agent via :func:`build_agent` + ``ainvoke`` with one
         :class:`ExperimentCallbackHandler`.
       * ``HIGH``: :func:`build_high_level_workflow`.
       * ``LOW``: :func:`build_low_level_workflow` with ``spec.subagents``.
    8. Save ``result.json``, ``metrics.json``, ``reproducibility.json``,
       ``environment.json``.
    9. Log ``experiment_end`` or ``experiment_error``; on failure save partial
       metrics and a minimal ``result.json``, mark ``status="error"``, record
       ``error_type``/``error``, and return the (failed) record with its real
       run identity instead of raising.

    Returns a :class:`RunRecord` describing the run.
    """
    if variant not in VARIANT_REGISTRY:
        raise ValueError(
            f"Unknown variant '{variant}'. Available variants: {_VARIANT_NAMES}"
        )

    # Validate callers' arguments before spending a run.
    MetricMatchMode(metric_match_mode)

    spec = VARIANT_REGISTRY[variant]

    # Validate the variant spec against config/experiments.yaml.
    experiment_config = get_experiment(spec.experiment_name)
    if experiment_config.decomposition != spec.decomposition:
        raise ValueError(
            f"Variant '{variant}' declares decomposition "
            f"{spec.decomposition!r} but experiment '{spec.experiment_name}' "
            f"declares {experiment_config.decomposition!r}."
        )

    # Reproducibility: seed the controllable randomness sources for this run.
    setup_reproducibility(seed)

    # Run context + event logger.
    context = RunContext.create(experiment_id=variant, instance_id=instance_id)
    logger = EventLogger(context.output_dir / "events.jsonl")

    config_hash: str = "pending"
    build_duration_ms: float | None = None
    execution_duration_ms: float | None = None
    total_duration_ms: float | None = None
    status: Literal["ok", "error"] = "ok"
    error_type: str | None = None
    error: str | None = None
    answer: Any = None
    final_report: Any = None
    structured_response: Any = None
    saved_report: dict[str, str | None] | None = None
    errors: list[str] = []
    result_file: str | None = None
    metrics: dict[str, Any] = {}

    run_start_ns = time.perf_counter_ns()

    logger.log(
        "experiment_start",
        experiment_id=context.experiment_id,
        run_id=context.run_id,
        trace_id=context.trace_id,
        instance_id=context.instance_id,
        variant=variant,
        run_index=run_index,
        seed=seed,
        task=task,
        config_hash=config_hash,
    )

    try:
        # Guardrail: every agent must be built through build_agent (temperature=0).
        await enforce_temperature_zero(spec.agent_configs)

        # Content-addressed hash of agent configs, prompts, and experiment config.
        prompts: dict[str, str] = {}
        for config_name in spec.agent_configs:
            agent_config_for_prompt = load_agent_config(config_name)
            prompt_path = str(agent_config_for_prompt.system_prompt_path)
            prompts[prompt_path] = agent_config_for_prompt.get_system_prompt()
        config_hash = compute_config_hash(
            spec.agent_configs,
            prompts,
            experiment_config.model_dump(),
        )

        # --- Build the agent topology and measure build duration ---
        build_start_ns = time.perf_counter_ns()

        if spec.decomposition == DecompositionLevel.NONE:
            # Single-agent baseline topology (same shape as run_baseline).
            agent_config = load_agent_config(spec.agent_configs[0])
            model_name = agent_config.model
            agent = await build_agent(agent_config)
            build_duration_ms = (
                time.perf_counter_ns() - build_start_ns
            ) / 1_000_000

            callback = ExperimentCallbackHandler(
                context=context,
                logger=logger,
                agent_id=spec.agent_configs[0],
                model_name=model_name,
            )
            metadata = {
                "run_id": context.run_id,
                "trace_id": context.trace_id,
                "experiment_id": context.experiment_id,
                "instance_id": context.instance_id,
                "variant": variant,
                "run_index": run_index,
                "agent_id": spec.agent_configs[0],
                "model": model_name,
            }
            execution_start_ns = time.perf_counter_ns()
            response = await agent.ainvoke(
                {"messages": [{"role": "user", "content": task}]},
                config={"callbacks": [callback], "metadata": metadata},
            )
            execution_duration_ms = (
                time.perf_counter_ns() - execution_start_ns
            ) / 1_000_000
            answer = _extract_final_answer(response)
            structured_response = response.get("structured_response")
            saved_report = _extract_saved_report(
                context.output_dir / "events.jsonl"
            )
            metrics = callback.get_metrics()
        else:
            # Multi-agent LangGraph workflow (high or low decomposition).
            if spec.decomposition == DecompositionLevel.HIGH:
                graph = build_high_level_workflow(
                    spec.agent_configs, variant, context, logger
                )
            else:
                graph = build_low_level_workflow(
                    spec.agent_configs, spec.subagents, variant, context, logger
                )
            build_duration_ms = (
                time.perf_counter_ns() - build_start_ns
            ) / 1_000_000

            initial_state = {
                "run_id": context.run_id,
                "experiment_name": variant,
                "task": task,
                "status": "running",
            }
            metadata = {
                "run_id": context.run_id,
                "trace_id": context.trace_id,
                "experiment_id": context.experiment_id,
                "instance_id": context.instance_id,
                "variant": variant,
                "run_index": run_index,
            }
            execution_start_ns = time.perf_counter_ns()
            final_state = await graph.ainvoke(
                initial_state,
                config={"recursion_limit": RECURSION_LIMIT, "metadata": metadata},
            )
            execution_duration_ms = (
                time.perf_counter_ns() - execution_start_ns
            ) / 1_000_000
            answer = final_state.get("report_answer")
            final_report = final_state.get("final_report")
            structured_response = final_state.get("structured_response")
            errors = final_state.get("errors") or []
            # The finaliser persists the report through save_report; capture
            # that output from the event stream instead of saving a second time.
            saved_report = _extract_saved_report(
                context.output_dir / "events.jsonl"
            )
            metrics = _aggregate_metrics_from_events(
                context.output_dir / "events.jsonl"
            )

        total_duration_ms = (
            time.perf_counter_ns() - run_start_ns
        ) / 1_000_000

        node_errors = [str(item) for item in errors]
        report_path = saved_report.get("report_path") if saved_report else None
        report_file_exists = bool(report_path) and Path(report_path).is_file()
        report_content_ok = False
        content_error: str | None = None
        if report_file_exists:
            report_content_ok, content_error = _validate_report_content(
                report_path
            )

        # --- Report gate (B1 / M5): a run may only be "ok" when the
        # ``save_report`` tool persisted a report file with >= 1 argument.
        # An in-memory-only ``final_report`` is not sufficient. ---
        if status == "ok":
            if not report_file_exists:
                status = "error"
                error_type = "MissingReport"
                error = "Workflow finished without a persisted report file."
            elif not report_content_ok:
                status = "error"
                error_type = "EmptyReport"
                error = content_error or "Report content invalid."

        # --- Any intermediate node error forces the run to fail (M3). Only a
        # caught node exception can populate ``errors``; a normal finaliser
        # answer must never be classified as NodeError. ---
        node_error = _node_error_policy(errors)
        if node_error is not None:
            status = "error"
            error_type, error = node_error

        persist_errors = node_errors
        if not persist_errors and status == "error" and error:
            persist_errors = [error]

        # --- Benchmark quality metrics (best-effort), only for valid "ok"
        # runs. The persisted report is validated above, before evaluation, so
        # an invalid report is never scored (M4). ---
        if status == "ok" and report_content_ok:
            benchmark_data = _evaluate_saved_report(
                report_path,
                golden_dataset_path,
                metric_match_mode,
            )
        elif report_file_exists and not report_content_ok:
            benchmark_data = {"benchmark_status": "report_invalid"}
        elif report_file_exists:
            benchmark_data = {"benchmark_status": "not_evaluated"}
        else:
            benchmark_data = {"benchmark_status": "report_unavailable"}

        # --- Save run artifacts ---
        result_data = {
            "experiment_id": context.experiment_id,
            "run_id": context.run_id,
            "trace_id": context.trace_id,
            "instance_id": context.instance_id,
            "variant": variant,
            "run_index": run_index,
            "seed": seed,
            "base_seed": base_seed,
            "config_hash": config_hash,
            "task": task,
            "answer": answer,
            "status": status,
        }
        if final_report is not None:
            result_data["final_report"] = final_report
        if structured_response is not None:
            result_data["structured_response"] = structured_response
        if spec.decomposition != DecompositionLevel.NONE and answer is not None:
            result_data["report_answer"] = answer
        if saved_report is not None:
            result_data["report_id"] = saved_report["report_id"]
            result_data["report_path"] = saved_report["report_path"]
        result_data["benchmark_status"] = benchmark_data.get(
            "benchmark_status", "report_unavailable"
        )
        if benchmark_data.get("benchmark_status") == "evaluated":
            result_data["benchmark_metrics"] = _benchmark_metrics_for_result(
                benchmark_data
            )
            result_data["benchmark_match_mode"] = benchmark_data[
                "benchmark_match_mode"
            ]
            result_data["golden_dataset_version"] = benchmark_data[
                "golden_dataset_version"
            ]
        elif "benchmark_error" in benchmark_data:
            result_data["benchmark_error"] = benchmark_data["benchmark_error"]
        if persist_errors:
            result_data["errors"] = persist_errors
        if error is not None:
            result_data["error_type"] = error_type
            result_data["error"] = error
        save_json(context.output_dir / "result.json", result_data)
        result_file = str(context.output_dir / "result.json")

        metrics_data = {
            "run_id": context.run_id,
            "trace_id": context.trace_id,
            "instance_id": context.instance_id,
            "variant": variant,
            "run_index": run_index,
            "seed": seed,
            "base_seed": base_seed,
            "config_hash": config_hash,
            "status": status,
            "agent_build_duration_ms": build_duration_ms,
            "agent_execution_duration_ms": execution_duration_ms,
            "total_duration_ms": total_duration_ms,
            **metrics,
        }
        _merge_benchmark_metrics(metrics_data, benchmark_data)
        if persist_errors:
            metrics_data["errors"] = persist_errors
        if error is not None:
            metrics_data["error_type"] = error_type
            metrics_data["error"] = error
        save_json(context.output_dir / "metrics.json", metrics_data)
        metrics = metrics_data

        environment = capture_environment_fingerprint()
        write_reproducibility_artifacts(
            context.output_dir,
            seed=seed,
            base_seed=base_seed,
            run_index=run_index,
            config_hash=config_hash,
            environment=environment,
        )

        logger.log(
            "experiment_end",
            run_id=context.run_id,
            trace_id=context.trace_id,
            instance_id=context.instance_id,
            variant=variant,
            run_index=run_index,
            seed=seed,
            config_hash=config_hash,
            status=status,
            total_duration_ms=total_duration_ms,
            metrics=metrics,
        )

    except Exception as caught_error:  # noqa: BLE001 - failure is recorded, not raised
        status = "error"
        error_type = type(caught_error).__name__
        error = str(caught_error)
        persist_errors = [error]
        total_duration_ms = (
            time.perf_counter_ns() - run_start_ns
        ) / 1_000_000

        # Preserve run identity even on a hard failure: write a minimal
        # ``result.json`` alongside the partial metrics (M2 / m9).
        result_data = {
            "experiment_id": context.experiment_id,
            "run_id": context.run_id,
            "trace_id": context.trace_id,
            "instance_id": context.instance_id,
            "variant": variant,
            "run_index": run_index,
            "seed": seed,
            "base_seed": base_seed,
            "config_hash": config_hash,
            "task": task,
            "status": "error",
            "error_type": error_type,
            "error": error,
            "errors": persist_errors,
            "benchmark_status": "not_evaluated",
        }
        save_json(context.output_dir / "result.json", result_data)
        result_file = str(context.output_dir / "result.json")

        # Save partial metrics even when the run fails (mirrors run_baseline).
        partial_metrics = {
            "run_id": context.run_id,
            "trace_id": context.trace_id,
            "instance_id": context.instance_id,
            "variant": variant,
            "run_index": run_index,
            "seed": seed,
            "base_seed": base_seed,
            "config_hash": config_hash,
            "status": "error",
            "error_type": error_type,
            "error": error,
            "errors": persist_errors,
            "agent_build_duration_ms": build_duration_ms,
            "agent_execution_duration_ms": execution_duration_ms,
            "total_duration_ms": total_duration_ms,
            **metrics,
        }
        save_json(context.output_dir / "metrics.json", partial_metrics)
        metrics = partial_metrics

        try:
            environment = capture_environment_fingerprint()
            write_reproducibility_artifacts(
                context.output_dir,
                seed=seed,
                base_seed=base_seed,
                run_index=run_index,
                config_hash=config_hash,
                environment=environment,
            )
        except Exception:  # noqa: BLE001, S110 - reproducibility artifacts are best-effort
            pass

        logger.log(
            "experiment_error",
            run_id=context.run_id,
            trace_id=context.trace_id,
            instance_id=context.instance_id,
            variant=variant,
            run_index=run_index,
            seed=seed,
            config_hash=config_hash,
            status="error",
            error_type=error_type,
            error=error,
            total_duration_ms=total_duration_ms,
        )

    return RunRecord(
        variant=variant,
        run_index=run_index,
        seed=seed,
        base_seed=base_seed,
        instance_id=context.instance_id,
        run_id=context.run_id,
        trace_id=context.trace_id,
        output_dir=str(context.output_dir),
        config_hash=config_hash,
        status=status,
        error_type=error_type,
        error=error,
        metrics=metrics,
        result_file=result_file,
        duration_ms=total_duration_ms,
    )


async def run_experiment_variant(
    *,
    task: str,
    instance_id: str | None = None,
    variant: str,
    seed: int | None = None,
    num_runs: int = 3,
    golden_dataset_path: Path | str | None = None,
    metric_match_mode: str = "fuzzy",
) -> VariantResult:
    """Run ``num_runs`` executions of one variant and aggregate into a VariantResult.

    Per-run seeds are derived deterministically from the base seed and run index
    via :func:`derive_seed`. A failing run is recorded with ``status="error"``
    and does not cancel the remaining runs.
    """
    if variant not in VARIANT_REGISTRY:
        raise ValueError(
            f"Unknown variant '{variant}'. Available variants: {_VARIANT_NAMES}"
        )

    MetricMatchMode(metric_match_mode)
    if num_runs < 1:
        raise ValueError("num_runs must be at least 1")

    spec = VARIANT_REGISTRY[variant]

    # Resolve the base seed once per variant when called directly. The suite
    # always passes a single already-resolved base seed for all variants.
    if seed is None:
        seed = random.SystemRandom().randint(0, 2**32 - 1)
    base_seed = seed

    if instance_id is None:
        instance_id = _derive_instance_id(task)

    runs: list[RunRecord] = []
    for run_index in range(num_runs):
        run_seed = derive_seed(base_seed, run_index)
        try:
            record = await run_decomposition_workflow(
                task=task,
                instance_id=instance_id,
                variant=variant,
                run_index=run_index,
                seed=run_seed,
                base_seed=base_seed,
                golden_dataset_path=golden_dataset_path,
                metric_match_mode=metric_match_mode,
            )
        except Exception as error:  # noqa: BLE001 - one failing run does not cancel the variant
            record = RunRecord(
                variant=variant,
                run_index=run_index,
                seed=run_seed,
                base_seed=base_seed,
                instance_id=instance_id,
                run_id="",
                trace_id="",
                output_dir="",
                config_hash="",
                status="error",
                error_type=type(error).__name__,
                error=str(error),
                metrics={},
                result_file=None,
                duration_ms=None,
            )
        runs.append(record)

    # Per-variant manifest + latest-run pointer.
    variant_dir = PROJECT_ROOT / "data" / "experiments" / variant
    variant_dir.mkdir(parents=True, exist_ok=True)
    manifest_entries = [
        {
            "run_index": record.run_index,
            "run_id": record.run_id,
            "output_dir": record.output_dir,
            "seed": record.seed,
            "base_seed": record.base_seed,
            "config_hash": record.config_hash,
            "status": record.status,
            "error_type": record.error_type,
            "error": record.error,
        }
        for record in runs
    ]
    save_json(
        variant_dir / "runs_manifest.json",
        {"variant": variant, "runs": manifest_entries},
    )

    completed = [record for record in runs if record.status == "ok" and record.run_id]
    if completed:
        latest_link = variant_dir / "latest"
        target = f"run_{completed[-1].run_id}"
        try:
            if latest_link.is_symlink() or latest_link.exists():
                latest_link.unlink()
            os.symlink(target, latest_link)
        except OSError:
            pass

    config_hash = runs[0].config_hash if runs else ""

    return VariantResult(
        variant=variant,
        config_hash=config_hash,
        experiment_name=spec.experiment_name,
        runs=runs,
        succeeded=sum(1 for record in runs if record.status == "ok"),
        failed=sum(1 for record in runs if record.status == "error"),
    )


async def run_experiment_suite(
    *,
    task: str,
    instance_id: str | None = None,
    variants: list[str] | None = None,
    seed: int | None = None,
    num_runs: int = 3,
    compare: bool = True,
    golden_dataset_path: Path | str | None = None,
    metric_match_mode: str = "fuzzy",
) -> SuiteResult:
    """Run the full experiment matrix and optionally produce a comparison report.

    Defaults to all six registry variants. Variants run sequentially. When
    ``compare=True``, builds a :class:`SuiteComparison` and writes
    ``comparison.json`` into the suite directory. Always writes
    ``suite_manifest.json``.
    """
    if variants is None:
        variants = list(VARIANT_REGISTRY)
    for variant in variants:
        if variant not in VARIANT_REGISTRY:
            raise ValueError(
                f"Unknown variant '{variant}'. Available variants: {_VARIANT_NAMES}"
            )

    # Validate configuration once, before any run is spent.
    MetricMatchMode(metric_match_mode)
    if num_runs < 1:
        raise ValueError("num_runs must be at least 1")

    # Resolve the suite base seed exactly once; every variant and run derives
    # its seed from this value (M1).
    resolved_base_seed = (
        seed if seed is not None else random.SystemRandom().randint(0, 2**32 - 1)
    )

    if instance_id is None:
        instance_id = _derive_instance_id(task)

    resolved_golden_path = _resolve_golden_dataset_path(golden_dataset_path)

    # Preflight the golden dataset once. Runs stay non-fatal, but a typo must
    # not silently produce a suite with no benchmark metrics (m4).
    golden_dataset_available = False
    golden_dataset_error: str | None = None
    try:
        load_golden_dataset(resolved_golden_path)
        golden_dataset_available = True
    except Exception as error:  # noqa: BLE001 - metrics are best-effort
        golden_dataset_error = str(error)
        logger.warning(
            "!!! BENCHMARK METRICS UNAVAILABLE: could not load golden dataset "
            "at {}: {}. The suite will run but no quality metrics can be "
            "computed. !!!",
            resolved_golden_path,
            error,
        )

    suite_id = str(uuid.uuid4())
    suite_dir = PROJECT_ROOT / "data" / "experiments" / "suites" / f"run_{suite_id}"
    suite_dir.mkdir(parents=True, exist_ok=True)

    variant_results: list[VariantResult] = []
    for variant in variants:
        result = await run_experiment_variant(
            task=task,
            instance_id=instance_id,
            variant=variant,
            seed=resolved_base_seed,
            num_runs=num_runs,
            golden_dataset_path=golden_dataset_path,
            metric_match_mode=metric_match_mode,
        )
        variant_results.append(result)

    golden_dataset_version = next(
        (
            run.metrics.get("golden_dataset_version")
            for result in variant_results
            for run in result.runs
            if run.metrics.get("golden_dataset_version")
        ),
        None,
    )

    evaluated_runs = sum(
        1
        for result in variant_results
        for run in result.runs
        if run.metrics.get("benchmark_status") == "evaluated"
    )
    benchmark_metrics_available = golden_dataset_available and evaluated_runs > 0
    if golden_dataset_available and not benchmark_metrics_available:
        logger.warning(
            "!!! BENCHMARK METRICS UNAVAILABLE: no run produced an evaluated "
            "report (0 of {} runs). !!!",
            sum(len(result.runs) for result in variant_results),
        )

    comparison = None
    if compare:
        environment = capture_environment_fingerprint()
        comparison = build_suite_comparison(
            task=task,
            instance_id=instance_id,
            base_seed=resolved_base_seed,
            num_runs=num_runs,
            variant_results=variant_results,
            environment=environment,
            metric_match_mode=metric_match_mode,
            golden_dataset_version=golden_dataset_version,
            golden_dataset_path=str(resolved_golden_path),
        )
        write_comparison_report(suite_dir, comparison)

    suite_manifest = {
        "suite_id": suite_id,
        "suite_dir": str(suite_dir),
        "task": task,
        "instance_id": instance_id,
        "base_seed": resolved_base_seed,
        "num_runs": num_runs,
        "metric_match_mode": metric_match_mode,
        "golden_dataset_path": str(resolved_golden_path),
        "golden_dataset_version": golden_dataset_version,
        "golden_dataset_available": golden_dataset_available,
        "golden_dataset_error": golden_dataset_error,
        "benchmark_metrics_available": benchmark_metrics_available,
        "evaluated_runs": evaluated_runs,
        "variants": [
            {
                "variant": result.variant,
                "config_hash": result.config_hash,
                "experiment_name": result.experiment_name,
                "succeeded": result.succeeded,
                "failed": result.failed,
                "runs": [
                    {
                        "run_index": run.run_index,
                        "run_id": run.run_id,
                        "output_dir": run.output_dir,
                        "seed": run.seed,
                        "base_seed": run.base_seed,
                        "config_hash": run.config_hash,
                        "status": run.status,
                        "error_type": run.error_type,
                        "error": run.error,
                        "duration_ms": run.duration_ms,
                    }
                    for run in result.runs
                ],
            }
            for result in variant_results
        ],
        "comparison": (
            comparison.model_dump(mode="json") if comparison is not None else None
        ),
    }
    save_json(suite_dir / "suite_manifest.json", suite_manifest)

    return SuiteResult(
        task=task,
        instance_id=instance_id,
        base_seed=resolved_base_seed,
        num_runs=num_runs,
        variants=variant_results,
        suite_dir=str(suite_dir),
        comparison=comparison,
    )
