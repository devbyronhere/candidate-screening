"""What model calls cost, in US dollars, from the token counts each Attempt records.

Prices per million tokens come from ``llm_price_usd_per_million_tokens``. An attempt with no
token counts (a timeout, an API error, a replayed call recorded without usage) costs nothing,
since nothing was billed or nothing is known. A model missing from the price table is charged
at the dearest price in it, so an unpriced model can only overstate spend, never hide it
(docs/decisions/claude-calls-json-outputs-two-step.md, cost limit per screening).

Cache reads and writes aren't counted: an Attempt keeps only input and output tokens. With the
system prompt cached this can understate spend, which is fine for a limit set far above the
measured cost.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from screening.agent.gateway import Attempt
from screening.settings import Settings, TokenPrice

_PER = 1_000_000  # prices are per million tokens


def _price(model: str, settings: Settings) -> TokenPrice:
    prices = settings.llm_price_usd_per_million_tokens
    if model in prices:
        return prices[model]
    return max(prices.values(), key=lambda p: (p.output, p.input))


def attempt_cost_usd(attempt: Attempt, settings: Settings) -> float:
    if attempt.input_tokens is None and attempt.output_tokens is None:
        return 0.0
    price = _price(attempt.model, settings)
    tokens_in = attempt.input_tokens or 0
    tokens_out = attempt.output_tokens or 0
    return (tokens_in * price.input + tokens_out * price.output) / _PER


def cost_usd(attempts: Iterable[Attempt | Mapping[str, Any]], settings: Settings) -> float:
    """Total cost of some attempts, as Attempts or as the dicts a turn trace stores."""
    total = 0.0
    for a in attempts:
        attempt = a if isinstance(a, Attempt) else Attempt(**a)
        total += attempt_cost_usd(attempt, settings)
    return total


def over_limit(spent_usd: float, settings: Settings) -> bool:
    return spent_usd > settings.max_cost_per_screening_usd
