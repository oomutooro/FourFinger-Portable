"""Walk forward through frozen archives with the same decision rules as the worker."""

import json
from collections import Counter, defaultdict
from pathlib import Path

import backtest
import entry_lab
import forward
import market_rules
import rules
from portfolio import ASSETS, FRAMES
from timeframe_review import LOWER, inside, votes

ROOT = Path(__file__).resolve().parent


def price(ts, mid, crypto):
    if crypto:
        return forward.forecast_price(forward.Tick(ts, mid, mid, True))
    half = mid * backtest.HALF_SPREAD
    return forward.Tick(ts, mid - half, mid + half)


def replay(symbol, frame, rows, children, groups):
    crypto = symbol not in ASSETS
    step = FRAMES[frame] * 60
    parts = defaultdict(list)
    for r in children:
        parts[r[0] // step * step].append(r)
    flags = rules.signals(backtest.crypto_frame(rows), True) if crypto else None
    for i in range(449 if crypto else 120, len(rows) - 11):
        ts = rows[i][0]
        if rows[i - 1][0] != ts - step or rows[i + 11][0] != ts + 11 * step:
            continue
        side = forward.direction(sum(inside(parts[ts - step], frame, ts)))
        if not side:
            continue
        recent = rows[i - 120:i]
        entry = price(ts, rows[i][1], crypto)
        cost = -100 * forward.forecast_result(symbol, side, entry, entry)[1]
        call = {"predictions": {"lower": side}, "votes": {}}
        choice = entry_lab.plan(recent, step, call, entry, cost)
        if choice["horizon"]:
            if flags is not None:
                # Crypto entry flags at i are shifted by one completed candle.
                f = flags.loc[i]
                call["votes"] = {
                    name: int(f[f"buy{j}"]) - int(f[f"short_buy{j}"])
                    for j, name in enumerate(rules.names)
                }
            else:
                try:
                    call["votes"] = votes(market_rules.evaluate(recent, step, ts), False)
                except ValueError:
                    continue
            choice = entry_lab.plan(recent, step, call, entry, cost)
        results = {}
        for h in entry_lab.HORIZONS:
            exit_quote = price(ts + h * step, rows[i + h - 1][4], crypto)
            results[h] = forward.forecast_result(symbol, side, entry, exit_quote)[1]
        for group in (ASSETS.get(symbol, "Crypto"), symbol + " " + frame, "All"):
            stats = groups[group]
            stats["n"] += 1
            stats.update(results)
            stats[choice["reason"]] += 1
            if choice["reason"] == "Test":
                stats["selected"] += results[choice["horizon"]]
                stats["same"] += results[1]


def main():
    groups = defaultdict(Counter)
    for source in ("markets", "crypto"):
        book = json.loads((ROOT / f"forward-{source}.json").read_text("utf8"))
        for s in book["series"].values():
            symbol, frame = s["symbol"], s["frame"]
            try:
                rows, children = [
                    backtest.load_series(symbol, f, book["trial"])["rows"]
                    for f in (frame, LOWER[frame])
                ]
            except FileNotFoundError:
                continue
            replay(symbol, frame, rows, children, groups)
    lines = [
        "# Entry and holding period replay", "",
        "Cumulative simulated USD per group at $100 per call. Overlapping tests share prices.",
        "The four fixed exits use every complete lower vote with 12 consecutive future bars.",
        "Selected uses only accepted calls. Same entries compares their one-bar exits.",
        "Signals use completed candles. Entry uses the next open and exits use closes.",
        "Assumed full spread 2 bp, plus 1 bp slippage per side for Markets or 5 bp for crypto.",
        "Crypto also includes 10 bp fees per side. No financing, account limits or intrabar stops.",
        "Missing archives are excluded, including Markets M1. The archive was previously explored.",
        "This is descriptive research. Do not add rows or treat these as portfolio results.", "",
        "| Group | Windows | 1 | 3 | 6 | 12 | Calls | Selected | Same entries 1 | Cost veto | Conflict | Level veto | Warmup |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, s in sorted(groups.items()):
        lines.append(
            f"| {label} | {s['n']} | {s[1]:.3f} | {s[3]:.3f} | {s[6]:.3f} | {s[12]:.3f} | "
            f"{s['Test']} | {s['selected']:.3f} | {s['same']:.3f} | {s['Costs exceed estimate']} | "
            f"{s['Opposing strategy']} | {s['Level in path']} | {s['Insufficient history']} |"
        )
    (ROOT / "reports" / "entry-lab.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
