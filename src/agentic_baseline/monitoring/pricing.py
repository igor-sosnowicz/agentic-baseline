"""Model pricing (USD per 1M tokens) used to calculate experiment-run costs.

Paid / standard list prices are the authoritative source, so a run that
happened to be free (free tier, promotional credit, etc.) is still costed
at the paid rate. Prices drift; ``PRICING_VERSION`` / ``PRICING_SOURCE``
are stamped on every cost artifact so historical runs stay interpretable.

Override or extend these rates by dropping a ``config/pricing.yaml`` at the
repository root:

    pricing_version: "2026-12-24"
    source: "provider rate cards"
    models:
      deepseek/deepseek-v4.1-flash-1017:
        input: 0.098
        output: 0.294
        cache_read: 0.0029
      gemini-2.5-flash:
        input: 0.30
        output: 2.50
        cache_read: 0.03
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

#: Version stamp of the rate table below. Bump whenever rates change.
PRICING_VERSION = "2026-12-24"
#: Source of the rates (stamped on every cost artifact).
PRICING_SOURCE = "provider rate cards (OpenRouter / Google AI Studio), Dec 2026"

MODEL_PRICING: dict[str, dict[str, float | None]] = {
    # OpenRouter (paid / standard list price, per 1M tokens).
    # Source: official OpenRouter API / model page, observed Dec 20-24 2026.
    "deepseek/deepseek-v4.1-flash-1017": {
        "input": 0.098,
        "output": 0.294,
        "cache_read": 0.0029,
    },
    # Google Gemini (paid / standard list price, per 1M tokens).
    # Deprecated Dec 1 2026 but still the configured fallback model.
    # Source: Google AI Studio pricing page, verified Dec 18-22 2026.
    "gemini-2.5-flash": {
        "input": 0.30,
        "output": 2.50,
        "cache_read": 0.03,
    },
}

_PRICING_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "pricing.yaml"


def load_pricing_overrides(path: Path | str | None = None) -> None:
    """Merge optional ``config/pricing.yaml`` overrides into ``MODEL_PRICING``.

    Best-effort: a missing or malformed file is silently ignored so the
    in-code table always provides a fallback.
    """
    if path is None:
        path = _PRICING_CONFIG_PATH
    path = Path(path)
    if not path.is_file():
        return
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - never crash on bad pricing config
        return
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, dict):
        return
    for model, rates in models.items():
        if not isinstance(rates, dict):
            continue
        MODEL_PRICING[str(model)] = {
            "input": rates.get("input"),
            "output": rates.get("output"),
            "cache_read": rates.get("cache_read"),
        }


# Apply optional overrides at import time (never fatal).
load_pricing_overrides()


def _lookup_pricing(model: str) -> dict[str, Any] | None:
    """Find pricing for a model, tolerating provider-prefixed ids.

    An exact match wins. Otherwise a bare model name registered in
    ``MODEL_PRICING`` is matched against the part after the last ``/``
    (e.g. ``openrouter/deepseek/deepseek-v4.1-flash-1017`` ->
    ``deepseek-v4.1-flash-1017``).
    """
    pricing = MODEL_PRICING.get(model)

    if pricing is None and "/" in model:
        pricing = MODEL_PRICING.get(model.rsplit("/", 1)[-1])

    return pricing


def calculate_cost(
    usage: dict[str, Any],
    model: str,
) -> float | None:
    """Calculate USD cost from token usage using paid list prices.

    Returns ``None`` when the model has no pricing entry, token counts are
    missing, or a required price (input/output, or cache_read when cache
    tokens are present) is unset. A ``None`` result means "cost unknown at
    paid prices", never ``0.00`` free.
    """
    pricing = _lookup_pricing(model)

    if pricing is None:
        return None

    input_tokens = usage.get("input_tokens")
    output_tokens = usage.get("output_tokens")
    cache_tokens = usage.get("cache_read_tokens")

    if input_tokens is None or output_tokens is None:
        return None

    if pricing["input"] is None or pricing["output"] is None:
        return None

    cache_tokens = cache_tokens or 0
    regular_input = max(0, input_tokens - cache_tokens)

    if cache_tokens and pricing["cache_read"] is None:
        return None

    cost = (
        regular_input * pricing["input"]
        + output_tokens * pricing["output"]
    )

    if cache_tokens:
        cost += cache_tokens * pricing["cache_read"]

    return cost / 1_000_000
