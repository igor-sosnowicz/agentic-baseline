"""Pydantic data models for the experiment orchestrator."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from agentic_baseline.config.schemas import DecompositionLevel


class MetricSummary(BaseModel):
    """Aggregated statistics for a single metric across runs."""

    count: int
    mean: float | None = None
    std: float | None = None
    min: float | None = None
    max: float | None = None


class VariantSummary(BaseModel):
    """Summary statistics for a single experiment variant."""

    variant: str
    config_hash: str
    experiment_name: str
    succeeded: int
    failed: int
    num_runs: int
    metrics: dict[str, MetricSummary]
    success_rate: float
    failure_rate: float


class SuiteComparison(BaseModel):
    """Comparison of variants for a single task/instance."""

    task: str
    instance_id: str
    base_seed: int | None = None
    num_runs: int
    variants: dict[str, VariantSummary]
    rankings: dict[str, list[str]]
    metric_match_mode: str | None = None
    golden_dataset_version: str | None = None
    golden_dataset_path: str | None = None


class EnvironmentFingerprint(BaseModel):
    """Snapshot of the environment in which experiments were run."""

    python_version: str
    platform: str
    package_versions: dict[str, str]
    numpy_present: bool


class RunRecord(BaseModel):
    """Record of a single experiment run."""

    variant: str
    run_index: int
    seed: int
    base_seed: int | None = None
    instance_id: str | None = None
    run_id: str
    trace_id: str
    output_dir: str
    config_hash: str
    status: Literal["ok", "error"]
    error_type: str | None = None
    error: str | None = None
    metrics: dict[str, Any]
    result_file: str | None = None
    duration_ms: float | None = None


class VariantResult(BaseModel):
    """Aggregated results for a single variant across all its runs."""

    variant: str
    config_hash: str
    experiment_name: str
    runs: list[RunRecord]
    succeeded: int
    failed: int


class SuiteResult(BaseModel):
    """Full results for a suite of variants on one task/instance."""

    task: str
    instance_id: str | None = None
    base_seed: int | None = None
    num_runs: int
    variants: list[VariantResult]
    suite_dir: str
    comparison: SuiteComparison | None = None


class VariantSpec(BaseModel):
    """Specification of an experiment variant to run."""

    name: Literal[
        "general-baseline",
        "general-high-level",
        "general-low-level",
        "specific-baseline",
        "specific-high-level",
        "specific-low-level",
    ]
    description: str
    task_framing: Literal["general", "task"]
    decomposition: DecompositionLevel
    agent_configs: list[str]
    experiment_name: str | None = None
    subagents: dict[str, list[str]] = Field(default_factory=dict)
