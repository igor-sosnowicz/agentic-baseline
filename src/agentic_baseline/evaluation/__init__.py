"""Contradictor benchmark evaluation utilities."""

from agentic_baseline.evaluation.contradictor_metrics import (
    BenchmarkDiagnostics,
    BenchmarkEvaluation,
    BenchmarkMetrics,
    MetricMatchMode,
    evaluate_report,
    evaluation_provenance,
    metrics_as_flat_dict,
    normalize_text,
    text_similarity,
)
from agentic_baseline.evaluation.golden_dataset import (
    ArgumentKey,
    GoldenArgumentRow,
    GoldenDataset,
    PairKey,
    load_golden_dataset,
)

__all__ = [
    "ArgumentKey",
    "BenchmarkDiagnostics",
    "BenchmarkEvaluation",
    "BenchmarkMetrics",
    "GoldenArgumentRow",
    "GoldenDataset",
    "MetricMatchMode",
    "PairKey",
    "evaluate_report",
    "evaluation_provenance",
    "load_golden_dataset",
    "metrics_as_flat_dict",
    "normalize_text",
    "text_similarity",
]
