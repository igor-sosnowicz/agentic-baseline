"""Offline tests for usage and cost extraction in the monitoring callbacks."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from agentic_baseline.monitoring.callbacks import (
    ExperimentCallbackHandler,
    extract_usage,
)
from agentic_baseline.monitoring.context import RunContext
from agentic_baseline.monitoring.events import EventLogger
from agentic_baseline.monitoring.pricing import (
    MODEL_PRICING,
    PRICING_SOURCE,
    PRICING_VERSION,
)

OPENROUTER_MODEL = "deepseek/deepseek-v4.1-flash-1017"


def _response(
    *,
    usage_metadata: dict | None = None,
    response_metadata: dict | None = None,
) -> SimpleNamespace:
    message = SimpleNamespace(
        usage_metadata=usage_metadata,
        response_metadata=response_metadata,
    )
    generation = SimpleNamespace(message=message)
    return SimpleNamespace(generations=[[generation]])


def _handler(tmp_path, model: str = OPENROUTER_MODEL) -> ExperimentCallbackHandler:
    context = RunContext(
        experiment_id="exp",
        run_id="run",
        instance_id="instance",
        trace_id="trace",
        started_at=datetime.now(UTC),
        output_dir=tmp_path,
    )
    logger = EventLogger(tmp_path / "events.jsonl")
    return ExperimentCallbackHandler(context, logger, "agent", model)


def test_extract_usage_keeps_token_fields_and_reads_provider_cost() -> None:
    response = _response(
        usage_metadata={
            "input_tokens": 10,
            "output_tokens": 4,
            "total_tokens": 14,
            "input_token_details": {"cache_read": 2},
            "output_token_details": {"reasoning": 1},
        },
        response_metadata={"usage": {"cost": 0.0012}},
    )

    usage = extract_usage(response)

    assert usage["input_tokens"] == 10
    assert usage["output_tokens"] == 4
    assert usage["total_tokens"] == 14
    assert usage["cache_read_tokens"] == 2
    assert usage["reasoning_tokens"] == 1
    assert usage["cost"] == pytest.approx(0.0012)


@pytest.mark.parametrize(
    "response_metadata, usage_metadata",
    [
        ({"usage": {"cost": 0.03}}, {}),
        ({"token_usage": {"cost": 0.03}}, {}),
        ({}, {"cost": 0.03}),
    ],
)
def test_extract_usage_reads_all_provider_cost_paths(
    response_metadata: dict,
    usage_metadata: dict,
) -> None:
    usage = extract_usage(
        _response(
            usage_metadata=usage_metadata,
            response_metadata=response_metadata,
        )
    )

    assert usage["cost"] == pytest.approx(0.03)


def test_record_usage_sums_provider_reported_cost(tmp_path) -> None:
    handler = _handler(tmp_path)

    first_usage, first_cost, _ = handler.record_usage(
        _response(response_metadata={"usage": {"cost": 0.0012}})
    )
    second_usage, second_cost, _ = handler.record_usage(
        _response(response_metadata={"token_usage": {"cost": 0.0034}})
    )

    assert first_usage["cost"] == pytest.approx(0.0012)
    assert second_usage["cost"] == pytest.approx(0.0034)
    assert first_cost == pytest.approx(0.0012)
    assert second_cost == pytest.approx(0.0034)

    handler.model_calls = 2
    metrics = handler.get_metrics()
    assert metrics["total_cost_usd"] == pytest.approx(0.0046)
    assert handler.cost_is_complete is True


def test_record_usage_pricing_table_wins_over_provider_cost(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Paid list prices are authoritative: even a provider-reported $0.01
    # (e.g. a free-tier or promotional call) is costed at paid rates.
    monkeypatch.setitem(
        MODEL_PRICING,
        "priced-model",
        {"input": 1.0, "output": 1.0, "cache_read": None},
    )
    handler = _handler(tmp_path, model="openrouter/priced-model")

    usage, cost, cost_source = handler.record_usage(
        _response(
            usage_metadata={"input_tokens": 1_000_000, "output_tokens": 1_000_000},
            response_metadata={"usage": {"cost": 0.01}},
        )
    )

    # 1M input * $1.0/M + 1M output * $1.0/M = $2.00 (provider $0.01 ignored).
    assert usage["cost"] == pytest.approx(2.0)
    assert cost == pytest.approx(2.0)
    assert cost_source == "pricing_table"
    handler.model_calls = 1
    assert handler.get_metrics()["total_cost_usd"] == pytest.approx(2.0)
    assert handler.get_metrics()["cost_source"] == "pricing_table"
    assert handler.cost_is_complete is True


def test_record_usage_without_provider_cost_or_pricing_is_unknown(tmp_path) -> None:
    # Model has no pricing entry and provider reports no cost -> unknown.
    handler = _handler(tmp_path, model="unknown-model")

    usage, cost, cost_source = handler.record_usage(
        _response(
            usage_metadata={"input_tokens": 100, "output_tokens": 20},
            response_metadata={"usage": {"prompt_tokens": 100, "completion_tokens": 20}},
        )
    )

    assert usage["input_tokens"] == 100
    assert usage["output_tokens"] == 20
    assert "cost" in usage
    assert usage["cost"] is None
    assert cost is None
    assert cost_source == "unknown"
    assert handler.cost_is_complete is False
    handler.model_calls = 1
    assert handler.get_metrics()["total_cost_usd"] is None


@pytest.mark.parametrize("bad_cost", ["0.42", [0.42], -0.42, True, float("nan")])
def test_record_usage_ignores_malformed_provider_cost(
    tmp_path,
    bad_cost,
) -> None:
    handler = _handler(tmp_path)

    usage, cost, cost_source = handler.record_usage(
        _response(response_metadata={"usage": {"cost": bad_cost}})
    )

    assert usage["cost"] is None
    assert cost is None
    assert cost_source == "unknown"
    assert handler.cost_is_complete is False
    handler.model_calls = 1
    assert handler.get_metrics()["total_cost_usd"] is None


def test_record_usage_malformed_provider_cost_falls_back_to_pricing(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        MODEL_PRICING,
        "fallback-model",
        {"input": 1.0, "output": 2.0, "cache_read": None},
    )
    handler = _handler(tmp_path, model="openrouter/fallback-model")

    usage, cost, cost_source = handler.record_usage(
        _response(
            usage_metadata={"input_tokens": 1000, "output_tokens": 2000},
            response_metadata={"usage": {"cost": "not-a-number"}},
        )
    )

    # Malformed provider cost is ignored; usage["cost"] carries the
    # authoritative pricing-table cost.
    assert usage["cost"] == pytest.approx(0.005)
    # 1000 * $1.0/M + 2000 * $2.0/M
    assert cost == pytest.approx(0.005)
    assert cost_source == "pricing_table"
    assert handler.cost_is_complete is True


def test_record_usage_zero_cost_is_unknown(tmp_path) -> None:
    # A provider-reported cost of 0.0 is treated as unknown (same as None),
    # not as a valid free call.
    handler = _handler(tmp_path, model="unknown-model")

    usage, cost, cost_source = handler.record_usage(
        _response(response_metadata={"usage": {"cost": 0}})
    )

    assert usage["cost"] is None
    assert cost is None
    assert cost_source == "unknown"
    assert handler.cost_is_complete is False
    handler.model_calls = 1
    assert handler.get_metrics()["total_cost_usd"] is None


def test_get_metrics_total_cost_none_when_only_some_calls_priced(tmp_path) -> None:
    handler = _handler(tmp_path)

    handler.record_usage(_response(response_metadata={"usage": {"cost": 0.01}}))
    handler.record_usage(_response(response_metadata={"usage": {}}))

    assert handler.cost_is_complete is False
    handler.model_calls = 2
    assert handler.get_metrics()["total_cost_usd"] is None


def test_free_run_still_costed_at_paid_prices(tmp_path) -> None:
    # User requirement: even a free run ($0 provider cost) is costed at paid
    # list prices whenever tokens and pricing are available.
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setitem(
        MODEL_PRICING,
        "free-model",
        {"input": 1.0, "output": 2.0, "cache_read": None},
    )
    try:
        handler = _handler(tmp_path, model="openrouter/free-model")

        usage, cost, cost_source = handler.record_usage(
            _response(
                usage_metadata={
                    "input_tokens": 1_000_000,
                    "output_tokens": 1_000_000,
                },
                response_metadata={"usage": {"cost": 0}},  # free run
            )
        )

        assert usage["cost"] == pytest.approx(3.0)  # paid prices, not $0
        assert cost == pytest.approx(3.0)
        assert cost_source == "pricing_table"
        handler.model_calls = 1
        assert handler.get_metrics()["total_cost_usd"] == pytest.approx(3.0)
    finally:
        monkeypatch.undo()


def test_cost_source_aggregation(tmp_path) -> None:
    handler = _handler(tmp_path, model="unknown-model")

    # provider-reported cost only -> "provider"
    handler.record_usage(
        _response(response_metadata={"usage": {"cost": 0.01}})
    )
    # unpriced model, no provider cost -> "unknown"
    handler.record_usage(_response(response_metadata={"usage": {}}))
    handler.model_calls = 2
    metrics = handler.get_metrics()
    assert metrics["cost_source"] == "mixed"
    assert metrics["total_cost_usd"] is None  # incomplete


def test_cost_by_model_attribution(tmp_path, monkeypatch) -> None:
    monkeypatch.setitem(
        MODEL_PRICING,
        "model-a",
        {"input": 1.0, "output": 1.0, "cache_read": None},
    )
    monkeypatch.setitem(
        MODEL_PRICING,
        "model-b",
        {"input": 2.0, "output": 2.0, "cache_read": None},
    )

    handler_a = _handler(tmp_path, model="model-a")
    _usage, cost, _ = handler_a.record_usage(
        _response(
            usage_metadata={"input_tokens": 1_000_000, "output_tokens": 0},
        )
    )
    assert cost == pytest.approx(1.0)

    handler_b = _handler(tmp_path, model="model-b")
    _usage, cost, _ = handler_b.record_usage(
        _response(
            usage_metadata={"input_tokens": 0, "output_tokens": 1_000_000},
        )
    )
    assert cost == pytest.approx(2.0)

    assert handler_a.cost_by_model == {"model-a": pytest.approx(1.0)}
    assert handler_b.cost_by_model == {"model-b": pytest.approx(2.0)}


def test_get_metrics_includes_pricing_provenance(tmp_path) -> None:
    handler = _handler(tmp_path)
    metrics = handler.get_metrics()
    assert metrics["pricing_version"] == PRICING_VERSION
    assert metrics["pricing_source"] == PRICING_SOURCE
    assert "cost_complete" in metrics
    assert "cost_source" in metrics
    assert "cost_by_model" in metrics


def test_record_usage_unknown_when_any_call_unpriceable(tmp_path) -> None:
    handler = _handler(tmp_path, model="unknown-model")
    handler.record_usage(_response(response_metadata={"usage": {"cost": 0.01}}))
    handler.model_calls = 1
    metrics = handler.get_metrics()
    assert metrics["cost_source"] == "provider"
    assert metrics["total_cost_usd"] == pytest.approx(0.01)
