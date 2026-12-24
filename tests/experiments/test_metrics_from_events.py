"""Offline tests for best-effort event metric aggregation (m7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentic_baseline.experiments.orchestrator import (
    _aggregate_metrics_from_events,
)


def _write_events(path: Path, events: list[dict]) -> Path:
    with path.open("w", encoding="utf-8") as file:
        for event in events:
            file.write(json.dumps(event) + "\n")
    return path


def test_aggregate_sums_model_and_tool_events(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            {
                "event_type": "model_end",
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "cache_read_tokens": 2,
                    "reasoning_tokens": 1,
                },
                "cost": 0.25,
            },
            {
                "event_type": "model_end",
                "usage": {
                    "input_tokens": 20,
                    "output_tokens": 7,
                    "cache_read_tokens": 3,
                    "reasoning_tokens": 4,
                },
                "cost": 0.5,
            },
            {"event_type": "tool_end"},
            {"event_type": "tool_end"},
        ],
    )

    metrics = _aggregate_metrics_from_events(events_path)

    assert metrics["model_calls"] == 2
    assert metrics["tool_calls"] == 2
    assert metrics["input_tokens"] == 30
    assert metrics["output_tokens"] == 12
    assert metrics["cache_read_tokens"] == 5
    assert metrics["reasoning_tokens"] == 5
    assert metrics["total_cost_usd"] == 0.75


def test_aggregate_zero_model_calls(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [{"event_type": "tool_end"}, {"event_type": "tool_end"}],
    )

    metrics = _aggregate_metrics_from_events(events_path)

    assert metrics["model_calls"] == 0
    assert metrics["tool_calls"] == 2
    assert metrics["input_tokens"] is None
    assert metrics["total_cost_usd"] is None


def test_aggregate_malformed_usage_does_not_raise(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            {"event_type": "model_end", "usage": "not-a-dict", "cost": "free"},
            {
                "event_type": "model_end",
                "usage": {
                    "input_tokens": "many",
                    "output_tokens": 5,
                    "cache_read_tokens": [1],
                    "reasoning_tokens": None,
                },
                "cost": 0.1,
            },
            "not-an-event-object",
            {"event_type": "model_end", "usage": None, "cost": None},
        ],
    )

    metrics = _aggregate_metrics_from_events(events_path)

    assert metrics["model_calls"] == 3
    # Unknown token fields are reported as None, not summed.
    assert metrics["input_tokens"] is None
    assert metrics["cache_read_tokens"] is None
    assert metrics["reasoning_tokens"] is None
    # One model reported an output count; not all three did.
    assert metrics["output_tokens"] is None
    # One event had no numeric cost.
    assert metrics["total_cost_usd"] is None


def test_aggregate_missing_file_returns_empty(tmp_path: Path) -> None:
    metrics = _aggregate_metrics_from_events(tmp_path / "missing.jsonl")
    assert metrics["model_calls"] == 0
    assert metrics["tool_calls"] == 0
    assert metrics["total_cost_usd"] is None
    assert metrics["cost_complete"] is False
    assert metrics["cost_source"] == "unknown"
    assert metrics["cost_by_model"] == {}


def test_aggregate_attributes_cost_per_model(tmp_path: Path) -> None:
    events_path = _write_events(
        tmp_path / "events.jsonl",
        [
            {
                "event_type": "model_end",
                "model": "model-a",
                "usage": {"input_tokens": 1_000_000, "output_tokens": 0},
                "cost": 1.0,
                "cost_source": "pricing_table",
            },
            {
                "event_type": "model_end",
                "model": "model-b",
                "usage": {"input_tokens": 0, "output_tokens": 1_000_000},
                "cost": 2.0,
                "cost_source": "pricing_table",
            },
            {
                "event_type": "model_end",
                "model": "model-a",
                "usage": {"input_tokens": 500_000, "output_tokens": 0},
                "cost": 0.5,
                "cost_source": "pricing_table",
            },
            {"event_type": "tool_end"},
        ],
    )

    metrics = _aggregate_metrics_from_events(events_path)

    assert metrics["model_calls"] == 3
    assert metrics["total_cost_usd"] == pytest.approx(3.5)
    assert metrics["cost_complete"] is True
    assert metrics["cost_source"] == "pricing_table"
    assert metrics["cost_by_model"] == {
        "model-a": pytest.approx(1.5),
        "model-b": pytest.approx(2.0),
    }
