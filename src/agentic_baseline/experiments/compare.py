"""Metrics aggregation and comparison reports for experiment suites."""

from __future__ import annotations

import math
import statistics
from pathlib import Path

from agentic_baseline.evaluation import BenchmarkDiagnostics, BenchmarkMetrics
from agentic_baseline.experiments.schemas import (
    EnvironmentFingerprint,
    MetricSummary,
    RunRecord,
    SuiteComparison,
    VariantResult,
    VariantSummary,
)
from agentic_baseline.monitoring.storage import save_json

#: Operational metrics: lower is generally better for cost/duration, and
#: they are aggregated and ranked separately from benchmark quality.
OPERATIONAL_METRIC_NAMES: list[str] = [
    "total_duration_ms",
    "agent_execution_duration_ms",
    "model_calls",
    "tool_calls",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "reasoning_tokens",
    "total_cost_usd",
]

#: Contradictor benchmark quality metrics; higher is better. Derived from the
#: evaluation schema so a rename/addition cannot silently desynchronize the
#: aggregation and artifact writing.
QUALITY_METRIC_NAMES: list[str] = list(BenchmarkMetrics.model_fields)

#: Raw counts underlying a benchmark evaluation (aggregated as means). Derived
#: from the evaluation schema for the same reason as the quality metrics.
DIAGNOSTIC_NAMES: list[str] = list(BenchmarkDiagnostics.model_fields)

#: All metrics that are aggregated per variant. Operational metrics come first
#: to preserve the historical ordering; diagnostics are appended so their raw
#: means can be rendered alongside the quality metrics.
METRIC_NAMES: list[str] = [
    *OPERATIONAL_METRIC_NAMES,
    *QUALITY_METRIC_NAMES,
]

SMALL_SAMPLE_CAVEAT: str = (
    "Results are based on a small number of runs per variant (e.g., N=3). "
    "Mean and standard-deviation estimates are noisy, so rankings should be "
    "treated as indicative rather than conclusive."
)


def _metric_summary(values: list[float]) -> MetricSummary:
    """Compute count/mean/std/min/max for a single metric's values.

    Sample standard deviation is None when fewer than two values are present.
    """
    count = len(values)
    if count == 0:
        return MetricSummary(count=0)

    mean = statistics.mean(values)
    std = statistics.stdev(values) if count >= 2 else None
    return MetricSummary(
        count=count,
        mean=mean,
        std=std,
        min=min(values),
        max=max(values),
    )


def aggregate_variant_metrics(
    runs: list[RunRecord], experiment_name: str = ""
) -> VariantSummary:
    """Aggregate run records for one variant into a :class:`VariantSummary`.

    Per-metric statistics (count, mean, sample std, min, max) are computed
    from successful runs only; failed runs are excluded from the statistics
    but counted in ``succeeded``/``failed``.
    """
    if not runs:
        raise ValueError("aggregate_variant_metrics requires at least one run")

    variant = runs[0].variant
    config_hash = runs[0].config_hash

    succeeded = sum(1 for run in runs if run.status == "ok")
    failed = sum(1 for run in runs if run.status == "error")
    num_runs = len(runs)

    success_rate = succeeded / num_runs if num_runs else 0.0
    failure_rate = failed / num_runs if num_runs else 0.0

    metrics: dict[str, MetricSummary] = {}
    for name in [*METRIC_NAMES, *DIAGNOSTIC_NAMES]:
        values: list[float] = []
        for run in runs:
            if run.status != "ok":
                continue
            value = run.metrics.get(name)
            if value is None:
                continue
            try:
                values.append(float(value))
            except (TypeError, ValueError):
                continue
        metrics[name] = _metric_summary(values)

    return VariantSummary(
        variant=variant,
        config_hash=config_hash,
        experiment_name=experiment_name,
        succeeded=succeeded,
        failed=failed,
        num_runs=num_runs,
        metrics=metrics,
        success_rate=success_rate,
        failure_rate=failure_rate,
    )


def build_suite_comparison(
    task: str,
    instance_id: str,
    base_seed: int | None,
    num_runs: int,
    variant_results: list[VariantResult],
    environment: EnvironmentFingerprint | None = None,
    metric_match_mode: str | None = None,
    golden_dataset_version: str | None = None,
    golden_dataset_path: str | None = None,
) -> SuiteComparison:
    """Aggregate all :class:`VariantResult` objects into a :class:`SuiteComparison`.

    Each variant is bound to its exact config via ``config_hash`` (carried on
    every :class:`VariantSummary`). Rankings only include variants with at
    least one successful run (small-sample caveat applies). Cost and duration
    rankings are ascending (lower is better); benchmark quality rankings are
    descending (higher is better).
    """
    _ = environment  # SuiteComparison has no environment field; config_hash
                     # binds each variant to its exact config.

    variants: dict[str, VariantSummary] = {}
    for result in variant_results:
        variants[result.variant] = aggregate_variant_metrics(
            result.runs, experiment_name=result.experiment_name
        )

    eligible = [
        name
        for name, summary in variants.items()
        if summary.succeeded > 0
    ]

    def _rank(metric: str, *, descending: bool = False) -> list[str]:
        scored: list[tuple[float, str]] = []
        for name in eligible:
            metric_summary = variants[name].metrics.get(metric)
            if (
                metric_summary is not None
                and metric_summary.count > 0
                and metric_summary.mean is not None
                and math.isfinite(metric_summary.mean)
            ):
                scored.append((metric_summary.mean, name))
        if descending:
            scored.sort(key=lambda item: (-item[0], item[1]))
        else:
            scored.sort(key=lambda item: (item[0], item[1]))
        return [name for _, name in scored]

    rankings = {
        "by_cost": _rank("total_cost_usd"),
        "by_duration": _rank("total_duration_ms"),
        "by_argument_level_f1": _rank(
            "argument_level_f1", descending=True
        ),
        "by_pair_level_f1": _rank("pair_level_f1", descending=True),
    }

    return SuiteComparison(
        task=task,
        instance_id=instance_id,
        base_seed=base_seed,
        num_runs=num_runs,
        variants=variants,
        rankings=rankings,
        metric_match_mode=metric_match_mode,
        golden_dataset_version=golden_dataset_version,
        golden_dataset_path=golden_dataset_path,
    )


def write_comparison_report(suite_dir: Path, comparison: SuiteComparison) -> str:
    """Write ``comparison.json`` and ``comparison.md``; return the JSON path."""
    suite_dir.mkdir(parents=True, exist_ok=True)
    path = suite_dir / "comparison.json"
    save_json(path, comparison.model_dump(mode="json"))
    (suite_dir / "comparison.md").write_text(
        format_comparison_markdown(comparison), encoding="utf-8"
    )
    return str(path)


def _format(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.4f}"


def _append_metric_table(
    lines: list[str],
    summary: VariantSummary,
    names: list[str],
) -> None:
    """Append a count/mean/std/min/max table for ``names``."""
    lines.append("| Metric | Count | Mean | Std | Min | Max |")
    lines.append("|---|---|---|:---:|:---:|:---:|")
    for metric in names:
        metric_summary = summary.metrics.get(metric)
        if metric_summary is None or metric_summary.count == 0:
            continue
        lines.append(
            f"| {metric} | {metric_summary.count} | "
            f"{_format(metric_summary.mean)} | "
            f"{_format(metric_summary.std)} | "
            f"{_format(metric_summary.min)} | "
            f"{_format(metric_summary.max)} |"
        )
    lines.append("")


def format_comparison_markdown(comparison: SuiteComparison) -> str:
    """Render a human-readable markdown report of a :class:`SuiteComparison`."""
    lines: list[str] = []

    lines.append(f"# Suite Comparison: {comparison.task}")
    lines.append("")
    lines.append(f"- **Instance:** {comparison.instance_id}")
    lines.append(f"- **Base seed:** {comparison.base_seed}")
    lines.append(f"- **Runs per variant:** {comparison.num_runs}")
    if comparison.metric_match_mode is not None:
        lines.append(f"- **Metric match mode:** {comparison.metric_match_mode}")
    if comparison.golden_dataset_version is not None:
        lines.append(
            f"- **Golden dataset version:** "
            f"{comparison.golden_dataset_version}"
        )
    if comparison.golden_dataset_path is not None:
        lines.append(
            f"- **Golden dataset path:** {comparison.golden_dataset_path}"
        )
    lines.append("")

    lines.append("## Variants")
    lines.append("")

    for name in sorted(comparison.variants):
        summary = comparison.variants[name]
        lines.append(f"### {name}")
        lines.append("")
        lines.append(f"- **Config hash:** {summary.config_hash}")
        lines.append(
            f"- **Runs:** {summary.num_runs} "
            f"(succeeded: {summary.succeeded}, failed: {summary.failed})"
        )
        lines.append(
            f"- **Success rate:** {summary.success_rate:.1%}  "
            f"| **Failure rate:** {summary.failure_rate:.1%}"
        )
        lines.append("")

        lines.append("**Benchmark quality**")
        lines.append("")
        _append_metric_table(lines, summary, QUALITY_METRIC_NAMES)

        diagnostic_metrics = [
            metric
            for metric in DIAGNOSTIC_NAMES
            if (
                summary.metrics.get(metric) is not None
                and summary.metrics[metric].count > 0
            )
        ]
        if diagnostic_metrics:
            lines.append("**Benchmark diagnostics (mean counts)**")
            lines.append("")
            lines.append("| Diagnostic | Mean |")
            lines.append("|---|---:|")
            for metric in diagnostic_metrics:
                lines.append(
                    f"| {metric} | "
                    f"{_format(summary.metrics[metric].mean)} |"
                )
            lines.append("")

        lines.append("**Operational metrics**")
        lines.append("")
        _append_metric_table(lines, summary, OPERATIONAL_METRIC_NAMES)

    lines.append("## Rankings")
    lines.append("")
    lines.append(
        "Ranked by mean metric across successful runs only; variants with no "
        "successful runs are excluded."
    )
    lines.append("")

    any_successful = any(
        summary.succeeded > 0 for summary in comparison.variants.values()
    )

    def _no_ranking_message(metric_kind: str) -> str:
        if any_successful:
            return f"_No {metric_kind} metrics available._"
        return "_No variant with successful runs._"

    lines.append("### By total cost (ascending)")
    lines.append("")
    cost_ranking = comparison.rankings.get("by_cost", [])
    if cost_ranking:
        for position, name in enumerate(cost_ranking, start=1):
            summary = comparison.variants[name]
            mean = summary.metrics.get(
                "total_cost_usd", MetricSummary(count=0)
            ).mean
            lines.append(f"{position}. {name} — mean cost ${_format(mean)}")
    else:
        lines.append(_no_ranking_message("operational"))
    lines.append("")

    lines.append("### By total duration (ascending)")
    lines.append("")
    duration_ranking = comparison.rankings.get("by_duration", [])
    if duration_ranking:
        for position, name in enumerate(duration_ranking, start=1):
            summary = comparison.variants[name]
            mean = summary.metrics.get(
                "total_duration_ms", MetricSummary(count=0)
            ).mean
            lines.append(f"{position}. {name} — mean duration {_format(mean)} ms")
    else:
        lines.append(_no_ranking_message("operational"))
    lines.append("")

    lines.append("## Rankings by quality")
    lines.append("")
    lines.append(
        "Ranked by mean benchmark score across successful runs only; higher "
        "is better and variants with no successful runs are excluded."
    )
    lines.append("")

    quality_rankings = [
        (
            "argument_level_f1",
            "by_argument_level_f1",
            "argument-level F1",
        ),
        ("pair_level_f1", "by_pair_level_f1", "pair-level F1"),
    ]
    for metric, ranking_key, label in quality_rankings:
        lines.append(f"### By {label} (descending)")
        lines.append("")
        ranking = comparison.rankings.get(ranking_key, [])
        if ranking:
            for position, name in enumerate(ranking, start=1):
                summary = comparison.variants[name]
                mean = summary.metrics.get(
                    metric, MetricSummary(count=0)
                ).mean
                lines.append(
                    f"{position}. {name} — mean {label} {_format(mean)}"
                )
        else:
            lines.append(_no_ranking_message("benchmark"))
        lines.append("")

    lines.append("## Caveats")
    lines.append("")
    lines.append(f"> {SMALL_SAMPLE_CAVEAT}")
    lines.append("")

    return "\n".join(lines)
