"""Estimate the cost of a call from token counts and the prices in config."""


def estimate_cost(
    config: dict, model: str, input_tokens: int, output_tokens: int, searches: int = 0
) -> float | None:
    prices = (config.get("prices") or {}).get(model) or {}
    if prices.get("input") is None or prices.get("output") is None:
        return None
    cost = input_tokens / 1e6 * prices["input"] + output_tokens / 1e6 * prices["output"]
    if searches and prices.get("per_1k_searches") is not None:
        cost += searches / 1000 * prices["per_1k_searches"]
    return round(cost, 4)
