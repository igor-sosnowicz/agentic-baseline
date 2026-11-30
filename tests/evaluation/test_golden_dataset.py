"""Tests for golden dataset loading and validation."""

import json
from pathlib import Path

import pytest

from agentic_baseline.evaluation import (
    GoldenArgumentRow,
    GoldenDataset,
    load_golden_dataset,
)


def _annotation() -> dict:
    return {
        "version": "direct-v1",
        "arguments": [
            {
                "id": 1,
                "claim": {"text": "Claim one"},
                "evidence": [
                    {"text": "Evidence one"},
                    {"text": "Evidence two"},
                ],
            },
            {
                "id": 2,
                "claim": {"text": "Claim two"},
                "evidence": [{"text": "Evidence three"}],
            },
        ],
        "relations": [{"a": 1, "b": 2}],
    }


def test_from_annotation_dict_expands_rows_and_pairs() -> None:
    dataset = GoldenDataset.from_annotation_dict(_annotation())

    assert dataset.version == "direct-v1"
    assert dataset.arguments == [
        GoldenArgumentRow(
            argument_id=1, claim="Claim one", evidence="Evidence one"
        ),
        GoldenArgumentRow(
            argument_id=1, claim="Claim one", evidence="Evidence two"
        ),
        GoldenArgumentRow(
            argument_id=2, claim="Claim two", evidence="Evidence three"
        ),
    ]

    expected_pairs = {
        (
            ("Evidence one", "Claim one"),
            ("Evidence three", "Claim two"),
        ),
        (
            ("Evidence three", "Claim two"),
            ("Evidence two", "Claim one"),
        ),
    }
    assert dataset.pairs == expected_pairs


def test_from_annotation_dict_accepts_explicit_relation_endpoints() -> None:
    annotation = _annotation()
    annotation["relations"] = [
        {
            "source_argument_id": 2,
            "target_argument_id": 1,
            "type": "counterargues",
        }
    ]

    dataset = GoldenDataset.from_annotation_dict(annotation)

    assert len(dataset.pairs) == 2


def test_from_annotation_dict_rejects_invalid_shapes() -> None:
    with pytest.raises(ValueError, match="version"):
        GoldenDataset.from_annotation_dict(
            {"arguments": [], "relations": []}
        )

    with pytest.raises(ValueError, match="'arguments' must be a list"):
        GoldenDataset.from_annotation_dict(
            {"version": "v1", "arguments": {}, "relations": []}
        )

    missing_claim = {
        "version": "v1",
        "arguments": [{"id": 1, "evidence": [{"text": "Evidence"}]}],
        "relations": [],
    }
    with pytest.raises(ValueError, match="claim"):
        GoldenDataset.from_annotation_dict(missing_claim)

    missing_evidence_text = {
        "version": "v1",
        "arguments": [
            {"id": 1, "claim": {"text": "Claim"}, "evidence": [{}]}
        ],
        "relations": [],
    }
    with pytest.raises(ValueError, match="evidence"):
        GoldenDataset.from_annotation_dict(missing_evidence_text)


def test_from_annotation_dict_rejects_duplicate_argument_ids() -> None:
    annotation = _annotation()
    annotation["arguments"].append(
        {
            "id": 1,
            "claim": {"text": "Duplicate"},
            "evidence": [{"text": "Duplicate evidence"}],
        }
    )

    with pytest.raises(ValueError, match="Duplicate"):
        GoldenDataset.from_annotation_dict(annotation)


def test_load_golden_dataset_reads_json(tmp_path: Path) -> None:
    path = tmp_path / "argument-annotations.json"
    path.write_text(json.dumps(_annotation()), encoding="utf-8")

    dataset = load_golden_dataset(path)

    assert isinstance(dataset, GoldenDataset)
    assert dataset.version == "direct-v1"
    assert len(dataset.arguments) == 3
    assert len(dataset.pairs) == 2


def test_load_golden_dataset_rejects_malformed_json(tmp_path: Path) -> None:
    path = tmp_path / "argument-annotations.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(ValueError, match="not valid JSON"):
        load_golden_dataset(path)
