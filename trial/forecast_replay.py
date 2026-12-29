"""Read-only replay of archived forecasts and a separate cooldown counterfactual."""

import json
from collections import defaultdict
from datetime import datetime
from itertools import pairwise
from pathlib import Path

import backtest
import forward
from portfolio import ASSETS, FRAMES
from timeframe_review import LOWER, inside

ROOT = Path(__file__).resolve().parent


def cooldown(trades):
    """Drop blocked entries without inventing replacement fills."""
    until = {}
    skipped = []
    for p in sorted(trades, key=lambda x: x["opened"]):
        key = (p["symbol"], p["frame"], p["side"])
        if p["opened"] < until.get(key, 0):
            skipped.append(p)
        elif p["pnl"] < 0 and p["reason"] in ("Stop", "Trailing stop"):
            until[key] = p["closed"] + 3 * FRAMES[p["frame"]] * 60
    return skipped


def replay(symbol, frame, rows, children, totals):
    step = FRAMES[frame] * 60
    groups = defaultdict(list)
    for row in children:
        groups[row[0] // step * step].append(row)
    crypto = symbol not in ASSETS

    def quote(ts, mid):
        if crypto:
            return forward.forecast_price(forward.Tick(ts, mid, mid, True))
        half = mid * backtest.HALF_SPREAD
        return forward.Tick(ts, mid - half, mid + half)

    for previous, bar in pairwise(rows):
        ts = bar[0]
        if previous[0] + step != ts:
            continue
        parts = inside(groups[previous[0]], frame, ts)
        vote = forward.direction(sum(parts))
        parent = forward.direction(previous[4] - previous[1])
        if not parent or not vote:
            continue
        calls = {"lower": vote, "parent": parent, "agreement": vote if vote == parent else 0}
        groups_to_score = [ASSETS.get(symbol, "Crypto"), "All", symbol, frame]
        if symbol == "XAUUSD":
            groups_to_score.append(symbol + " " + frame)
        for group in groups_to_score:
            forward.score_returns(
                totals[group], symbol, calls, quote(ts, bar[1]), quote(ts + step, bar[4])
            )


def main():
    totals = defaultdict(dict)
    report = ["# Forecast cost review", "", "## Archived one-candle simulation", "",
              "Each row groups the same matched windows differently. Do not add rows together.",
              "Each call uses $100. A skipped call earns zero. Dollar totals overlap in time.",
              "Entry uses the next open and exit uses that candle’s close. No intrabar stops.",
              "Prices include an assumed 2 bp full spread, slippage of 1 bp per side for Markets",
              "or 5 bp per side plus 10 bp fees per side for crypto. No financing or borrow fees.",
              "Signals require a non-flat parent and a non-tied complete lower vote.",
              "Agreement trades only when the two forecasts match. No portfolio filters.",
              "Markets has no archived M1 here, so M5 results cover crypto only.", "",
              "| Group | Windows | Lower gross | Lower net | Parent net | Agreement calls | Agreement net |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    notes = []
    for source in ("markets", "crypto"):
        book = json.loads((ROOT / f"forward-{source}.json").read_text("utf8"))
        start = book["trial"]
        for series in book["series"].values():
            symbol, frame = series["symbol"], series["frame"]
            try:
                rows = backtest.load_series(symbol, frame, start)["rows"]
                children = backtest.load_series(symbol, LOWER[frame], start)["rows"]
            except FileNotFoundError:
                continue
            replay(symbol, frame, rows, children, totals)
        trades = [p for p in book["closed"] if p["rule"] == "stack"]
        skipped = cooldown(trades)
        net = sum(p["pnl"] for p in trades)
        change = -sum(p["pnl"] for p in skipped)
        notes.append(f"| {source} | {datetime.fromtimestamp(book['at'])} | {len(trades)} | "
                     f"{net:.3f} | {len(skipped)} | {net + change:.3f} | {change:+.3f} |")
    for group, results in sorted(totals.items()):
        lower, parent, agree = (results[k] for k in ("lower", "parent", "agreement"))
        report.append(f"| {group} | {lower['n']} | {lower['gross']:.3f} | {lower['net']:.3f} | "
                      f"{parent['net']:.3f} | {agree['n']} | {agree['net']:.3f} |")
    report.extend(["", "## Cooldown applied retrospectively to closed Four EMA trend trades", "",
                   "After a losing stop, exclude entries for three bar lengths on the same symbol,",
                   "frame and side. Keep all other recorded fills unchanged. No replacement trades.",
                   "This isolates one protection. It does not recreate the Guarded breakout strategy.",
                   "", "| Source | Local cutoff | Closed | Net USD | Skipped | Filtered USD | Difference |",
                   "|---|---|---:|---:|---:|---:|---:|", *notes, ""])
    path = ROOT / "reports" / "forecast-costs.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(report), encoding="utf8")


if __name__ == "__main__":
    main()
