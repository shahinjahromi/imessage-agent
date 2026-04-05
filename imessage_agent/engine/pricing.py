"""Rough USD estimates from token counts; tune when Anthropic changes list prices."""

from __future__ import annotations

# USD per million tokens (input / output) — align with https://docs.anthropic.com/en/about-claude/pricing
_RATES: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-20250514": (3.0, 15.0),
    "claude-sonnet-4-5": (3.0, 15.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-haiku-3-5": (0.8, 4.0),
    "claude-opus-4": (5.0, 25.0),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    m = model.lower()
    pin, pout = 3.0, 15.0
    for prefix, rates in _RATES.items():
        if prefix in m:
            pin, pout = rates
            break
    return input_tokens * (pin / 1_000_000) + output_tokens * (pout / 1_000_000)
