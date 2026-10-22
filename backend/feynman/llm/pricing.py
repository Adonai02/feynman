"""Token prices, so each logged LLM call can store what it cost.

Source: https://ai.google.dev/gemini-api/docs/pricing (paid tier, standard), checked 2026-10-21.
Update this table when prices change; past rows keep the cost computed when they were logged.

Not covered here: Google Search grounding is billed per query (5,000 free per month shared
across Gemini 3 models, then $14 per 1,000), so it is counted in `llm_calls.search_queries`
and reported per month instead of being priced per call.
"""

from dataclasses import dataclass
from datetime import date, datetime

from feynman.llm.types import Usage


@dataclass(frozen=True)
class Rates:
    """USD per 1M tokens, effective from `since`. Long-context rates apply when the prompt exceeds `long_after`."""

    since: date
    input: float
    output: float
    cached: float
    long_after: int | None = None
    long_input: float | None = None
    long_output: float | None = None
    long_cached: float | None = None


PRICES: dict[str, list[Rates]] = {
    "gemini-3.1-pro-preview": [
        Rates(date.min, 2.00, 12.00, 0.20, long_after=200_000, long_input=4.00, long_output=18.00, long_cached=0.40),
    ],
    "gemini-3.8-flash": [
        Rates(date.min, 0.75, 3.75, 0.075),
        Rates(date(2027, 1, 1), 1.50, 7.50, 0.15),
    ],
    "gemini-3.5-flash-lite": [
        Rates(date.min, 0.30, 2.50, 0.03),
    ],
}


def rates_for(model: str, at: date) -> Rates | None:
    periods = [r for r in PRICES.get(model, []) if r.since <= at]
    return max(periods, key=lambda r: r.since) if periods else None


def cost_usd(model: str, usage: Usage, at: datetime) -> float | None:
    """Token cost of one call; None for a model not in the table (never a guess)."""
    rates = rates_for(model, at.date())
    if rates is None:
        return None
    prompt = usage.input_tokens or 0
    cached = usage.cached_tokens or 0
    tool_prompt = usage.tool_prompt_tokens or 0
    output = (usage.output_tokens or 0) + (usage.thinking_tokens or 0)
    inp, out, cache = rates.input, rates.output, rates.cached
    if rates.long_after is not None and prompt > rates.long_after:
        inp, out, cache = rates.long_input, rates.long_output, rates.long_cached
    return ((prompt - cached + tool_prompt) * inp + cached * cache + output * out) / 1_000_000
