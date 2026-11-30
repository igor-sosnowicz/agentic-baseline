"""Contradictor benchmark metrics with LLM-paraphrase tolerant matching.

The metric definitions mirror Contradictor's ``Benchmark``:

* arguments are identified by ``(evidence, claim)``;
* both golden data and predictions are expanded per evidence row;
* argument metrics use a set intersection after matching;
* pairs are undirected and derived from relation endpoints expanded by
  cross-product.

The only adaptation is matching.  Upstream uses exact string equality; this
module supports ``exact``, ``normalized`` and ``fuzzy`` match modes.  Fuzzy
matching builds a threshold bipartite graph and computes a maximum matching so
that every predicted argument is matched to at most one golden argument and
vice versa.
"""

from __future__ import annotations

import difflib
import re
import string
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from agentic_baseline.evaluation.golden_dataset import (
    ArgumentKey,
    GoldenDataset,
    PairKey,
)
from agentic_baseline.reporting.schemas import Report

#: Relation types that define a benchmark argument pair.
PAIR_RELATION_TYPES = frozenset({"counterargues", "contradicts"})

#: Fuzzy thresholds from the benchmark adaptation specification.
#: The claim threshold was lowered from 0.75 to 0.65 after the offline
#: `c03945ec` report check: genuine paraphrases of the same claim scored
#: 0.667-0.706 (e.g. "Religion is not inherently cruel; religious teachings
#: have also inspired charity..." vs "Religion is not inherently cruel, even
#: though some religious institutions have supported violence"), while the
#: next-best unrelated claims in that report scored <= 0.444.  0.65 recovers
#: the true matches without bridging unrelated claims.
CLAIM_SIMILARITY_THRESHOLD = 0.65
EVIDENCE_SIMILARITY_THRESHOLD = 0.45

#: Minimum normalized length for the substring similarity rule.
SUBSTRING_MIN_LENGTH = 15

_PUNCTUATION = (
    string.punctuation
    + "\u2018\u2019\u201c\u201d\u00ab\u00bb\u201e\u2026\u2013\u2014"
)
_TOKEN_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)


class MetricMatchMode(StrEnum):
    """How predicted arguments are matched against golden arguments."""

    EXACT = "exact"
    NORMALIZED = "normalized"
    FUZZY = "fuzzy"


class BenchmarkMetrics(BaseModel):
    """Contradictor benchmark metrics, each in ``[0.0, 1.0]``."""

    model_config = ConfigDict(extra="forbid")

    IoU_for_argument_extraction: float = Field(ge=0.0, le=1.0)
    argument_level_precision: float = Field(ge=0.0, le=1.0)
    argument_level_recall: float = Field(ge=0.0, le=1.0)
    argument_level_f1: float = Field(ge=0.0, le=1.0)
    pair_level_precision: float = Field(ge=0.0, le=1.0)
    pair_level_recall: float = Field(ge=0.0, le=1.0)
    pair_level_f1: float = Field(ge=0.0, le=1.0)


class BenchmarkDiagnostics(BaseModel):
    """Raw counts underlying a benchmark evaluation."""

    model_config = ConfigDict(extra="forbid")

    predicted_arguments: int = Field(ge=0)
    golden_arguments: int = Field(ge=0)
    matched_arguments: int = Field(ge=0)
    predicted_pairs: int = Field(ge=0)
    golden_pairs: int = Field(ge=0)
    matched_pairs: int = Field(ge=0)


class BenchmarkEvaluation(BaseModel):
    """A complete benchmark evaluation result."""

    model_config = ConfigDict(extra="forbid")

    metrics: BenchmarkMetrics
    diagnostics: BenchmarkDiagnostics
    match_mode: MetricMatchMode
    golden_dataset_version: str


def normalize_text(text: str) -> str:
    """Normalize text for the ``normalized`` match mode.

    Casefolds, collapses whitespace, and strips leading/trailing punctuation
    (including surrounding quotes).
    """
    collapsed = " ".join(text.casefold().split())
    return collapsed.strip(_PUNCTUATION + " \t\r\n")


def _tokens(normalized_text: str) -> set[str]:
    """Return alphanumeric tokens longer than two characters."""
    return {
        token
        for token in _TOKEN_PATTERN.findall(normalized_text)
        if len(token) > 2
    }


def _similarity_normalized(left: str, right: str) -> float:
    """Similarity of two already-normalized strings."""
    if left == right:
        return 1.0

    shorter, longer = (
        (left, right) if len(left) <= len(right) else (right, left)
    )

    best = difflib.SequenceMatcher(None, left, right).ratio()

    if len(shorter) >= SUBSTRING_MIN_LENGTH and shorter in longer:
        best = 1.0

    shorter_tokens = _tokens(shorter)
    if shorter_tokens:
        overlap = shorter_tokens & _tokens(longer)
        best = max(best, len(overlap) / len(shorter_tokens))

    return best


def text_similarity(left: str, right: str) -> float:
    """Similarity of two raw strings used by fuzzy argument matching."""
    return _similarity_normalized(normalize_text(left), normalize_text(right))


def _deduplicate(keys: list[ArgumentKey]) -> list[ArgumentKey]:
    """Deduplicate argument keys while preserving deterministic order."""
    return list(dict.fromkeys(keys))


def _build_adjacency(
    predicted_keys: list[ArgumentKey],
    golden_keys: list[ArgumentKey],
    match_mode: MetricMatchMode,
) -> list[list[int]]:
    """Build the predicted-to-golden matching graph for a match mode."""
    if match_mode is MetricMatchMode.EXACT:
        golden_index = {key: index for index, key in enumerate(golden_keys)}
        return [
            [golden_index[key]] if key in golden_index else []
            for key in predicted_keys
        ]

    if match_mode is MetricMatchMode.NORMALIZED:
        normalized_golden = [
            (normalize_text(key[0]), normalize_text(key[1]))
            for key in golden_keys
        ]
        adjacency: list[list[int]] = []
        for key in predicted_keys:
            normalized_predicted = (
                normalize_text(key[0]),
                normalize_text(key[1]),
            )
            adjacency.append(
                [
                    index
                    for index, golden in enumerate(normalized_golden)
                    if normalized_predicted == golden
                ]
            )
        return adjacency

    # Fuzzy.
    normalized_golden = [
        (normalize_text(key[0]), normalize_text(key[1]))
        for key in golden_keys
    ]
    adjacency = []
    for key in predicted_keys:
        predicted_evidence = normalize_text(key[0])
        predicted_claim = normalize_text(key[1])
        neighbours: list[int] = []
        for index, (golden_evidence, golden_claim) in enumerate(
            normalized_golden
        ):
            claim_similarity = _similarity_normalized(
                predicted_claim, golden_claim
            )
            if claim_similarity < CLAIM_SIMILARITY_THRESHOLD:
                continue
            evidence_similarity = _similarity_normalized(
                predicted_evidence, golden_evidence
            )
            if evidence_similarity >= EVIDENCE_SIMILARITY_THRESHOLD:
                neighbours.append(index)
        adjacency.append(neighbours)
    return adjacency


def _maximum_bipartite_matching(
    adjacency: list[list[int]], right_size: int
) -> dict[int, int]:
    """Kuhn's algorithm; returns ``{left_index: right_index}``."""
    match_right = [-1] * right_size

    def _augment(left: int, visited: list[bool]) -> bool:
        for right in adjacency[left]:
            if visited[right]:
                continue
            visited[right] = True
            if (
                match_right[right] == -1
                or _augment(match_right[right], visited)
            ):
                match_right[right] = left
                return True
        return False

    for left in range(len(adjacency)):
        _augment(left, [False] * right_size)

    return {
        left: right
        for right, left in enumerate(match_right)
        if left != -1
    }


def _precision_recall_f1(
    true_positives: int, predicted_count: int, golden_count: int
) -> tuple[float, float, float]:
    """Compute precision, recall and F1; empty denominators give 0.0."""
    precision = (
        true_positives / predicted_count if predicted_count else 0.0
    )
    recall = true_positives / golden_count if golden_count else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )
    return precision, recall, f1


def _coerce_match_mode(match_mode: MetricMatchMode | str) -> MetricMatchMode:
    """Coerce a string to a match mode with a clear error."""
    try:
        return MetricMatchMode(match_mode)
    except ValueError as error:
        valid = ", ".join(mode.value for mode in MetricMatchMode)
        raise ValueError(
            f"Unknown metric match mode {match_mode!r}; expected one of: {valid}."
        ) from error


def _report_mapping(report: dict | Report) -> dict:
    """Return a plain mapping for a persisted report or a ``Report`` model."""
    if isinstance(report, BaseModel):
        return report.model_dump(mode="python")
    if isinstance(report, dict):
        return report
    raise TypeError(
        "report must be a dict or a pydantic model, "
        f"got {type(report).__name__}."
    )


def _argument_id(value: object) -> str | None:
    """Normalize a report argument ID for relation lookup."""
    if value is None:
        return None
    return str(value)


def _extract_predicted_arguments(
    report: dict,
) -> tuple[dict[str, list[ArgumentKey]], list[ArgumentKey]]:
    """Expand report arguments into one ``(evidence, claim)`` row per evidence."""
    rows_by_id: dict[str, list[ArgumentKey]] = {}
    all_rows: list[ArgumentKey] = []

    for item in report.get("arguments") or []:
        if not isinstance(item, dict):
            continue
        argument_id = _argument_id(item.get("id"))
        claim = item.get("claim")
        if argument_id is None or not isinstance(claim, str):
            continue

        evidence_items = item.get("evidence") or []
        if not isinstance(evidence_items, list):
            continue

        argument_rows = [
            (evidence, claim)
            for evidence in evidence_items
            if isinstance(evidence, str)
        ]
        rows_by_id[argument_id] = argument_rows
        all_rows.extend(argument_rows)

    return rows_by_id, all_rows


def _relation_type(value: object) -> str | None:
    """Normalize a relation type value to a lowercase string."""
    value = getattr(value, "value", value)
    if not isinstance(value, str):
        return None
    return value.casefold()


def _extract_predicted_pairs(
    report: dict, rows_by_id: dict[str, list[ArgumentKey]]
) -> set[PairKey]:
    """Expand counterargument/contradiction relations into undirected pairs."""
    pairs: set[PairKey] = set()

    for relation in report.get("relations") or []:
        if not isinstance(relation, dict):
            continue
        if _relation_type(relation.get("type")) not in PAIR_RELATION_TYPES:
            continue

        source_id = _argument_id(relation.get("source_argument_id"))
        target_id = _argument_id(relation.get("target_argument_id"))
        if source_id is None or target_id is None:
            continue

        source_rows = rows_by_id.get(source_id)
        target_rows = rows_by_id.get(target_id)
        if not source_rows or not target_rows:
            continue

        for source in source_rows:
            for target in target_rows:
                first, second = sorted((source, target))
                pairs.add((first, second))

    return pairs


def evaluate_report(
    report: dict | Report,
    golden: GoldenDataset,
    match_mode: MetricMatchMode = MetricMatchMode.FUZZY,
) -> BenchmarkEvaluation:
    """Evaluate a persisted report against a golden dataset.

    Args:
        report: Persisted report dict or a ``Report`` model.  Findings and
            sources are ignored.
        golden: Expanded golden dataset.
        match_mode: Argument matching strategy; defaults to fuzzy.

    Returns:
        A complete benchmark evaluation.
    """
    match_mode = _coerce_match_mode(match_mode)
    report_data = _report_mapping(report)

    rows_by_id, predicted_rows = _extract_predicted_arguments(report_data)
    predicted_keys = _deduplicate(predicted_rows)
    golden_keys = _deduplicate([row.key for row in golden.arguments])

    adjacency = _build_adjacency(predicted_keys, golden_keys, match_mode)
    matching = _maximum_bipartite_matching(adjacency, len(golden_keys))
    matched_arguments = len(matching)
    matched_map = {
        predicted_keys[left]: golden_keys[right]
        for left, right in matching.items()
    }

    argument_precision, argument_recall, argument_f1 = _precision_recall_f1(
        matched_arguments, len(predicted_keys), len(golden_keys)
    )
    union_size = (
        len(predicted_keys) + len(golden_keys) - matched_arguments
    )
    iou = matched_arguments / union_size if union_size else 0.0

    predicted_pairs = _extract_predicted_pairs(report_data, rows_by_id)
    matched_pairs = 0
    for predicted_pair in predicted_pairs:
        left, right = predicted_pair
        matched_left = matched_map.get(left)
        matched_right = matched_map.get(right)
        if matched_left is None or matched_right is None:
            continue
        first, second = sorted((matched_left, matched_right))
        if (first, second) in golden.pairs:
            matched_pairs += 1

    pair_precision, pair_recall, pair_f1 = _precision_recall_f1(
        matched_pairs, len(predicted_pairs), len(golden.pairs)
    )

    return BenchmarkEvaluation(
        metrics=BenchmarkMetrics(
            IoU_for_argument_extraction=iou,
            argument_level_precision=argument_precision,
            argument_level_recall=argument_recall,
            argument_level_f1=argument_f1,
            pair_level_precision=pair_precision,
            pair_level_recall=pair_recall,
            pair_level_f1=pair_f1,
        ),
        diagnostics=BenchmarkDiagnostics(
            predicted_arguments=len(predicted_keys),
            golden_arguments=len(golden_keys),
            matched_arguments=matched_arguments,
            predicted_pairs=len(predicted_pairs),
            golden_pairs=len(golden.pairs),
            matched_pairs=matched_pairs,
        ),
        match_mode=match_mode,
        golden_dataset_version=golden.version,
    )


def metrics_as_flat_dict(
    evaluation: BenchmarkEvaluation | BenchmarkMetrics,
) -> dict[str, float]:
    """Return only the seven metric values, suitable for ``metrics.json``."""
    metrics = (
        evaluation.metrics
        if isinstance(evaluation, BenchmarkEvaluation)
        else evaluation
    )
    return metrics.model_dump()


def evaluation_provenance(
    evaluation: BenchmarkEvaluation,
) -> dict[str, str]:
    """Return provenance metadata describing how metrics were produced."""
    return {
        "benchmark_match_mode": str(evaluation.match_mode.value),
        "golden_dataset_version": evaluation.golden_dataset_version,
    }
