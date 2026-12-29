"""Prequential direction checks. This module cannot open or size positions."""

from conditions import condition
from market_rules import RULES
from portfolio import FRAMES
from rules import names

LOWER = {"M5": "M1", "M15": "M5", "M30": "M15", "H1": "M30"}


def votes(data, crypto):
    if crypto:
        return {
            k: int(bool(long)) - int(bool(short))
            for k, long, short in zip(names, data["buy"], data.get("shortBuy", [False] * len(names)))
        }
    return {
        k: int(all(data["checks"].get(k) or [False]))
        - int(all(data.get("short_checks", {}).get(k) or [False]))
        for k in RULES
    }


def inside(rows, frame, end):
    """Only the exact completed subdivisions of this parent bar are admissible."""
    step = FRAMES.get(LOWER[frame], 1) * 60
    times = list(range(end - FRAMES[frame] * 60, end, step))
    bars = [r for r in rows if times[0] <= r[0] < end]
    if [r[0] for r in bars] != times:
        return []
    return [(r[4] > r[1]) - (r[4] < r[1]) for r in bars]


def settle(review, rows, end, step):
    previous = review.get("last")
    if not previous:
        return
    if previous["end"] + step != end:
        review["missed"] = review.get("missed", 0) + 1
        return
    actual = (rows[-1][4] > rows[-1][1]) - (rows[-1][4] < rows[-1][1])
    for key, side in previous["predictions"].items():
        if side:
            score = review["scores"].setdefault(key, {"n": 0, "hits": 0})
            score["n"] += 1
            score["hits"] += int(actual == side)
    for name, side in previous["votes"].items():
        if not side:
            continue
        key = f"{previous['regime']}/{name}/{side}"
        record = review["history"].setdefault(key, {"sample": [], "until": 0})
        sample = (record["sample"] + [[previous["end"], int(actual == side)]])[-30:]
        record["sample"] = sample
        if len(sample) >= 3 and not any(hit for _, hit in sample[-3:]):
            record["until"] = end + 3 * step


def review_bar(series, data, lower, crypto):
    frame, end = series["frame"], series["end"]
    rows = data["candles"][:-1] if crypto else data["candles"]
    review = series.setdefault("review", {"scores": {}, "history": {}})
    if review.get("last", {}).get("end", 0) >= end:
        return
    step = FRAMES[frame] * 60
    settle(review, rows, end, step)
    parts = inside(lower, frame, end)
    regime = condition([r[4] for r in rows[-21:]])
    ranges = sorted(r[2] - r[3] for r in rows[-21:-1])
    if ranges[10] > 0 and rows[-1][2] - rows[-1][3] >= 2 * ranges[10]:
        regime = "Volatile"
    parent = (rows[-1][4] > rows[-1][1]) - (rows[-1][4] < rows[-1][1])
    majority = (sum(parts) > 0) - (sum(parts) < 0)
    calls = votes(data, crypto)
    ranked = []
    status = {}
    for name, side in calls.items():
        if not side:
            continue
        record = review["history"].get(f"{regime}/{name}/{side}", {})
        sample = record.get("sample", [])
        n = len(sample)
        rate = sum(hit for _, hit in sample) / n if n else 0
        if end < record.get("until", 0):
            reason = "Paused after 3 misses"
        elif n < 10 or len({ts // 86400 for ts, _ in sample}) < 3:
            reason = f"Learning · {n} outcomes"
        elif rate <= 0.5:
            reason = "At or below 50%"
        elif side != majority:
            reason = "Lower frame unconfirmed"
        else:
            ranked.append((rate, n, name))
            reason = f"{rate:.0%} of {n} correct"
        status[name] = reason
    chosen = max(ranked)[2] if ranked else ""
    review["last"] = {
        "end": end, "regime": regime, "parts": parts, "lower": LOWER[frame],
        "votes": calls, "status": status, "chosen": chosen,
        "predictions": {
            "lower": majority,
            "parent": parent if majority else 0,
            "agreement": majority if majority == parent else 0,
            "adaptive": calls.get(chosen, 0),
        },
    }
