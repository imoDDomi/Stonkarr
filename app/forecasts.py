"""Pure rules for the local forecast journal. No portfolio values are required."""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, Iterable, Optional


def exposure(stock: Dict[str, Any]) -> Optional[int]:
    """Model the published action, independently of the two predicted directions."""
    action = stock.get("status")
    held = stock.get("is_portfolio_holding", False)
    if action == "Verkauf pruefen" or (held and stock.get("thesis_broken_risk")):
        return 0
    if action in ("Kauf pruefen", "Aufstockung pruefen") or (held and action == "Halten"):
        return 100
    return None


def valid_close(value: Any) -> bool:
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def outcome(forecast: Dict[str, Any], closes: Dict[str, float], today: dt.date) -> Optional[Dict[str, Any]]:
    """Pick a specific trading session, even when evaluating several weeks late."""
    reference = forecast["reference_date"]
    # Never count a session before the briefing. The data provider may be delayed.
    start = max(reference, forecast["created_at"][:10])
    horizon = forecast["horizon_days"]
    # The original session must still be in the history. Otherwise a truncated
    # provider response could silently shift the target by several sessions.
    anchor = forecast.get("anchor_date") or reference
    basis = closes.get(anchor)
    if horizon not in (5, 20) or not valid_close(basis) or not valid_close(forecast["reference_price"]):
        return None
    if forecast.get("quote_at"):
        if not valid_close(forecast.get("anchor_close")) or reference not in closes:
            return None
        # Preserve the intraday quote, adjusting only for subsequent changes
        # in the provider's historical price scale (e.g. stock splits).
        basis = forecast["reference_price"] * (basis / forecast["anchor_close"])
    sessions = sorted(d for d in closes if start < d <= today.isoformat())
    if len(sessions) < horizon:
        return None
    target = sessions[horizon - 1]
    price = closes[target]
    if not valid_close(price):
        return None
    # Use the same series for both ends so a later split does not look like
    # a loss. The quote originally shown to the reader remains immutable.
    change = (price / basis - 1) * 100
    direction = forecast["direction"]
    hit = {"positiv": int(change > 0), "negativ": int(change < 0)}.get(direction)
    weight = forecast["exposure_pct"]
    return {
        "outcome_price": price, "outcome_date": target,
        "adjusted_reference_price": basis,
        "outcome_return_pct": round(change, 6), "outcome_hit": hit,
        "strategy_return_pct": round(change * weight / 100, 6) if weight is not None else None,
    }


def summarize(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """One equal-weight basket per briefing and horizon. Never count partial baskets."""
    by_horizon: Dict[int, list] = {5: [], 20: []}
    for row in rows:
        if not row["legacy_outcome"]:
            by_horizon[row["horizon_days"]].append(row)

    def average(values: list) -> Optional[float]:
        return round(sum(values) / len(values), 4) if values else None

    stats = {}
    for horizon, calls in by_horizon.items():
        evaluated = [f for f in calls if f["outcome_return_pct"] is not None]
        hits = [f["outcome_hit"] for f in evaluated if f["outcome_hit"] is not None]
        baskets: Dict[int, list] = {}
        for f in calls:
            if f["exposure_pct"] is not None:
                baskets.setdefault(f["run_id"], []).append(f)
        complete = [b for b in baskets.values() if all(f["strategy_return_pct"] is not None for f in b)]
        strategy = [sum(f["strategy_return_pct"] for f in b) / len(b) for b in complete]
        benchmark = [sum(f["outcome_return_pct"] for f in b) / len(b) for b in complete]
        stats[f"h{horizon}d"] = {
            "total_live_forecasts": len(calls),
            "evaluated_count": len(evaluated),
            "directional_evaluated_count": len(hits),
            "hit_rate_pct": round(100 * sum(hits) / len(hits), 1) if hits else None,
            "avg_return_pct": average([f["outcome_return_pct"] for f in evaluated]),
            "strategy_count": sum(len(b) for b in baskets.values()),
            "complete_runs": len(complete),
            "strategy_return_pct": average(strategy),
            "benchmark_return_pct": average(benchmark),
        }
    return stats
