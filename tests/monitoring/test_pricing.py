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
    assert calculate_cost(USAGE, "no-such-model/anything") is None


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


def test_calculate_cost_returns_none_when_prices_are_unset(monkeypatch) -> None:
    # A model entry exists but its prices are unset -> cost unknown, not 0.
    monkeypatch.setitem(
        MODEL_PRICING,
        "unpriced-model",
        {"input": None, "output": None, "cache_read": None},
    )
    assert calculate_cost(USAGE, "unpriced-model") is None


def test_calculate_cost_deepseek_paid_prices() -> None:
    # Paid OpenRouter list prices: $0.098 in / $0.294 out per 1M.
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert calculate_cost(usage, "deepseek/deepseek-v4.1-flash-1017") == pytest.approx(
        0.392
    )


def test_calculate_cost_gemini_paid_prices() -> None:
    # Paid Google list prices: $0.30 in / $2.50 out per 1M.
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert calculate_cost(usage, "gemini-2.5-flash") == pytest.approx(2.80)


def test_calculate_cost_applies_cache_read_discount() -> None:
    # 500k cached input of 1M input tokens at the cache_read rate.
    usage = {
        "input_tokens": 1_000_000,
        "output_tokens": 1_000_000,
        "cache_read_tokens": 500_000,
    }
    cost = calculate_cost(usage, "deepseek/deepseek-v4.1-flash-1017")
    expected = (
        500_000 * 0.098  # regular (uncached) input
        + 500_000 * 0.0029  # cached input read
        + 1_000_000 * 0.294  # output
    ) / 1_000_000
    assert cost == pytest.approx(expected)


def test_calculate_cost_missing_tokens_returns_none() -> None:
    assert (
        calculate_cost({"input_tokens": 100}, "deepseek/deepseek-v4.1-flash-1017")
        is None
    )
    assert (
        calculate_cost({"output_tokens": 100}, "deepseek/deepseek-v4.1-flash-1017")
        is None
    )
