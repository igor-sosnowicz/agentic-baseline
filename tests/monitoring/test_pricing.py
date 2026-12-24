"""Offline tests for model pricing lookup."""

from __future__ import annotations

import pytest

from agentic_baseline.monitoring.pricing import MODEL_PRICING, calculate_cost

USAGE = {
    "input_tokens": 1_000_000,
    "output_tokens": 1_000_000,
    "cache_read_tokens": 0,
}


def test_calculate_cost_unknown_model_is_none() -> None:
    assert calculate_cost(USAGE, "deepseek/deepseek-v4.1-flash-1017") is None


def test_calculate_cost_matches_exact_model_name(monkeypatch) -> None:
    monkeypatch.setitem(
        MODEL_PRICING,
        "exact-model",
        {"input": 1.0, "output": 2.0, "cache_read": None},
    )

    assert calculate_cost(USAGE, "exact-model") == pytest.approx(3.0)


def test_calculate_cost_matches_bare_name_after_provider_prefix(monkeypatch) -> None:
    monkeypatch.setitem(
        MODEL_PRICING,
        "suffix-model",
        {"input": 1.0, "output": 2.0, "cache_read": None},
    )

    assert calculate_cost(
        USAGE, "openrouter/deepseek/suffix-model"
    ) == pytest.approx(3.0)


def test_calculate_cost_returns_none_when_prices_are_unset() -> None:
    # ``gemini-2.5-flash`` exists but has no numeric prices.
    assert calculate_cost(USAGE, "gemini-2.5-flash") is None
