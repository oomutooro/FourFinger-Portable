"""Isolated, chronological alternatives to the cost-screened paper rules."""

import json
from pathlib import Path

import backtest
import entry_costs
import history
import live
import pandas as pd
from conditions import condition

REPORT = Path(__file__).with_name("experiment_data.js")
CROSS = "EMA 5/8"
VARIANTS = (
    "current",
    "alignment",
    "trend",
    "regime",
    "trail",
    "target",
    "cross",
    "confirmed",
    "crossTrail",
)
MEAN_REVERSION = {"bounce", "Range reversal"}


def regime_allows(agent, label):
    return label == ("Range" if agent in MEAN_REVERSION else "Rising")


def entry_variants(rows, steps, btc, crypto):
    """Build all decisions at the next open using completed bars through i-1."""
    closes = pd.Series([r[4] for r in rows], dtype=float)
    fast, slow, trend = (closes.ewm(span=n, adjust=False).mean().to_numpy() for n in (5, 8, 50))
    variants = {name: [] for name in ("alignment", "trend", "regime", "cross", "confirmed")}
    for i, buys, sells, atr in steps:
        if i < 21:
            raise ValueError("EMA tests need at least 21 completed bars")
        j = i - 1
        up = fast[j] > slow[j]
        rising = rows[j][4] > trend[j] > trend[j - 5]
        check = not crypto or btc.get(rows[i][0], False)
        crossed = atr is not None and check and up and fast[j - 1] <= slow[j - 1]
        down = atr is not None and fast[j] < slow[j] and fast[j - 1] >= slow[j - 1]
        label = condition([r[4] for r in rows[i - 21 : i]]) if buys else "Unknown"
        allowed = [agent for agent in buys if regime_allows(agent, label)]
        variants["alignment"].append((i, buys if up else [], sells, atr))
        variants["trend"].append((i, buys if rising else [], sells, atr))
        variants["regime"].append((i, allowed, sells, atr))
        for key, signal in (("cross", crossed), ("confirmed", crossed and rising)):
            variants[key].append((i, [CROSS] if signal else [], [CROSS] if down else [], atr))
    return variants


def experiment(data, btc, reference):
    symbol, frame, rows = data["symbol"], data["frame"], data["rows"]
    step = live.T[frame] * 60
    steps = list(backtest.decisions(rows, symbol, step, btc))
    if len(steps) < 2:
        raise ValueError(f"Too few test bars for {symbol} {frame}")
    base = backtest.replay(data, btc, steps=steps)
    # Check the entire unchanged replay before using a separate split for comparisons.
    fields = (
        "symbol",
        "frame",
        "group",
        "start",
        "first",
        "until",
        "bars",
        "tested",
        "blocked",
        "trades",
        "unfinished",
    )
    if any(base[field] != reference.get(field) for field in fields):
        raise ValueError(f"Regenerate the matching baseline for {symbol} {frame}")
    split = len(steps) * 7 // 10
    signals = entry_variants(rows, steps, btc, symbol in live.coins)
    results = {}
    for variant in VARIANTS:
        orders = signals["cross"] if variant == "crossTrail" else signals.get(variant, steps)
        segments = []
        for period in (orders[:split], orders[split:]):
            test = backtest.replay(
                data,
                btc,
                steps=period,
                settle=True,
                target_atr=2 if variant == "target" else None,
                trail_atr=2 if variant in ("trail", "crossTrail") else None,
            )
            # Keep exact times and net returns for drill-down without storing prices twice.
            segments.append([trade[:6] for trade in test["trades"]])
        results[variant] = segments
    return {
        "symbol": symbol,
        "frame": frame,
        "start": data["start"],
        "group": base["group"],
        "from": rows[steps[0][0]][0],
        "split": rows[steps[split][0]][0],
        "until": base["until"],
        "tests": results,
    }


def main():
    report = json.loads(backtest.REPORT.read_text("utf8").removeprefix("window.backtestData="))
    if report.get("screen") != entry_costs.VERSION:
        raise ValueError("The test and the saved cost rules differ")
    baseline = {(s["symbol"], s["frame"]): s for s in report["series"]}
    gates = {}
    series = []
    for i, (symbol, frame, start, _) in enumerate(history.jobs(), 1):
        if symbol in live.coins and frame not in gates:
            gates[frame] = backtest.btc_gate(backtest.load_series("BTC", frame, start)["rows"])
        data = backtest.load_series(symbol, frame, start)
        series.append(experiment(data, gates.get(frame, {}), baseline[symbol, frame]))
        if i % 30 == 0:
            print(i, "series checked", flush=True)
    output = {"version": 1, "screen": entry_costs.VERSION, "series": series}
    tmp = REPORT.with_suffix(".tmp")
    tmp.write_text(
        "window.experimentData=" + json.dumps(output, allow_nan=False, separators=(",", ":")),
        encoding="utf8",
    )
    tmp.replace(REPORT)
    print(len(series), "baseline replays verified, comparisons saved")


if __name__ == "__main__":
    main()
