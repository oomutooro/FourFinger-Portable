"""Review closed crypto trades within a single trial, instrument, strategy and entry condition."""

import json
from functools import lru_cache
from math import isfinite
from pathlib import Path

from entry_costs import VERSION

HISTORY = Path(__file__).with_name("backtest_data.js")
MINIMUM = {"history": 30, "paper": 10, "days": 3}
FROZEN = ()
CONDITIONS = ("Rising", "Falling", "Range")


def number(value):
    return type(value) in (int, float) and isfinite(value)


@lru_cache(maxsize=1)
def _read_report(start, revision):
    # A file replacement changes the cache key. Never execute the dashboard script.
    raw = HISTORY.read_text(encoding="utf8")
    prefix = "window.backtestData="
    if not raw.startswith(prefix):
        raise ValueError("Missing history header")
    report = json.loads(raw[len(prefix) :])
    if report.get("version") != 1:
        raise ValueError("Unsupported history format")
    if report.get("screen") != VERSION:
        return {}, {}
    metrics = {}
    labels = {}
    seen = set()
    for series in report["series"]:
        if series["group"] != "Crypto" or series["start"] != start:
            continue
        key = (series["symbol"], series["frame"])
        if key in seen or series["until"] > start:
            raise ValueError("Ambiguous history period")
        seen.add(key)
        labels[key] = series.get("labels", {})
        entries = set()
        for agent, condition, entry, exit_time, net, *_ in series["trades"]:
            if (
                condition not in CONDITIONS
                or not number(net)
                or not (0 < entry < exit_time <= series["until"])
                or (agent, entry) in entries
            ):
                raise ValueError("Invalid historical trade")
            entries.add((agent, entry))
            metrics.setdefault((*key, agent, condition), []).append(net)
    return metrics, labels


def evidence_multiplier(st, symbol, frame, agent, market_condition):
    """The screen can veto a paper entry. It cannot enlarge a risk-capped position."""
    if frame in FROZEN:
        return 0.0, f"{frame} frozen"
    if market_condition not in CONDITIONS:
        return 1.0, "Insufficient evidence"
    try:
        history, labels = _read_report(st["start"], HISTORY.stat().st_mtime_ns)
        observations = history.get((symbol, frame, agent, market_condition), [])
        if len(observations) < MINIMUM["history"]:
            return 1.0, "Insufficient evidence"
        prior = labels.get((symbol, frame), {})
        returns = []
        days = set()
        seen = set()
        for trade in st["books"][frame]["closed"]:
            if trade.get("side", 1) != 1:
                continue
            if trade.get("cost_screen") != VERSION:
                continue
            if trade.get("symbol") != symbol or trade.get("agent") != agent:
                continue
            entry = trade.get("entry_time")
            tag = trade.get("condition") or prior.get(str(entry))
            if tag != market_condition:
                continue
            end = trade.get("exit_time")
            cost, pnl = trade.get("cost"), trade.get("pnl")
            if (
                not (
                    number(entry)
                    and number(end)
                    and st["start"] <= entry <= end <= st["at"]
                    and number(cost)
                    and cost > 0
                    and number(pnl)
                )
                or entry in seen
            ):
                continue
            days.add(entry // 86400)
            returns.append(pnl / cost)
            seen.add(entry)
        if len(returns) < MINIMUM["paper"] or len(days) < MINIMUM["days"]:
            return 1.0, "Insufficient evidence"
        if sum(observations) > 0 and sum(returns) > 0:
            return 1.0, "Evidence-positive"
        return 0.0, "Evidence-negative"
    except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError, OverflowError):
        # A reporting failure must not stop monitoring open positions or alter normal sizing.
        return 1.0, "History unavailable"
