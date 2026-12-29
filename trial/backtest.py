"""Isolated strategy trials on frozen pre-trial candles. Never writes paper accounts."""

import gzip
import json
from math import isfinite
from pathlib import Path

import entry_costs
import history
import live
import market_rules
import pandas as pd
import portfolio
import rules
from conditions import condition

REPORT = Path(__file__).with_name("backtest_data.js")
# Midpoint history does not contain the bid and ask for each fill.
HALF_SPREAD = 0.0001


def load_series(symbol, frame, start):
    path = history.CACHE / f"{start}-{symbol}-{frame}.json.gz"
    data = json.loads(gzip.decompress(path.read_bytes()))
    if (data["symbol"], data["frame"], data["start"]) != (symbol, frame, start):
        raise ValueError("History belongs to another series or trial")
    step = live.T[frame] * 60
    last = 0
    for ts, op, high, low, c, *volume in data["rows"]:
        if (
            ts <= last
            or ts % step
            or ts + step > start
            or not 0 < low <= min(op, c) <= max(op, c) <= high < float("inf")
        ):
            raise ValueError("Invalid candle or overlap with trial")
        if symbol in live.coins and (
            len(volume) != 1 or not (0 <= volume[0] < float("inf")) or (last and ts != last + step)
        ):
            raise ValueError("Invalid crypto history")
        last = ts
    return data


def crypto_frame(rows):
    return pd.DataFrame(rows, columns=pd.Index(["ts", "open", "high", "low", "close", "volume"]))


def btc_gate(rows):
    bars = crypto_frame(rows)
    above = bars.close > bars.close.ewm(span=200, adjust=False).mean()
    return dict(zip(bars.ts, above.shift(fill_value=False)))


def decisions(rows, symbol, step, btc):
    """Yield orders known at this open. No intrabar values enter the signal calculation."""
    if symbol in live.coins:
        # signals shifts entries, exits and ATR by one. Burn in the EMA before using them.
        signals = rules.signals(crypto_frame(rows), True)
        for i, r in enumerate(signals.itertuples(index=False), start=200):
            if i < 449:
                continue
            ts = rows[i][0]
            buys = [
                name for j, name in enumerate(rules.names) if btc.get(ts) and getattr(r, f"buy{j}")
            ]
            sells = [name for j, name in enumerate(rules.names) if getattr(r, f"sell{j}")]
            yield i, buys, sells, r.atr
    else:
        for i in range(120, len(rows)):
            ts = rows[i][0]
            try:
                analysis = market_rules.evaluate(rows[i - 120 : i], step, ts)
            except ValueError:
                # Includes session gaps. Existing stops still run on the next observed price.
                yield i, [], [], None
                continue
            buys = [key for key, flags in analysis["checks"].items() if all(flags)]
            sells = [key for key, flag in analysis["exits"].items() if flag]
            yield i, buys, sells, analysis["atr"]


def enter(symbol, ts, op, prior, atr, crypto):
    if not isfinite(atr) or atr <= 0:
        return None
    if crypto:
        entry = op * (1 + live.slip)
        bid = op
    else:
        if portfolio.ASSETS[symbol] == "Stock CFDs" and not (
            portfolio.stock_session(ts) and portfolio.stock_session(ts - 1)
        ):
            return None
        entry = op * (1 + HALF_SPREAD) * (1 + portfolio.SLIP)
        bid = op * (1 - HALF_SPREAD)
        if abs(op - prior) > atr or entry - bid * (1 - portfolio.SLIP) > atr * 0.5:
            return None
    stop = entry - 2 * atr
    if not 0 < stop < bid:
        return None
    return {"ts": ts, "entry": entry, "stop": stop, "target": None if crypto else entry + 3 * atr}


def outcome(position, bar, step, sell, crypto):
    """Check opening gaps before exit signals. Resolve ambiguous intrabar hits stop first."""
    ts, op, high, low = bar[:4]
    bid = 1 if crypto else 1 - HALF_SPREAD
    stop, target = position["stop"], position["target"]
    if ts > position["ts"]:
        if op * bid <= stop:
            return ts, op * bid, "Stop"
        if target is not None and op * bid >= target:
            return ts, op * bid, "Target"
        if sell:
            return ts, op * bid, "Strategy exit"
        if not crypto and ts - position["ts"] >= 12 * step:
            return ts, op * bid, "Time limit"
    if low * bid <= stop:
        return ts + step, stop, "Stop"
    if target is not None and high * bid >= target:
        return ts + step, target, "Target"
    return None


def net_return(symbol, entry, bid):
    """Return after costs per dollar committed, including quote-to-USD conversion."""
    if symbol in live.coins:
        fill = bid * (1 - live.slip)
        return fill, fill * (1 - live.fee) / (entry * (1 + live.fee)) - 1
    fill = bid * (1 - portfolio.SLIP)
    ask = bid * (1 + HALF_SPREAD) / (1 - HALF_SPREAD)
    unit = {"symbol": symbol, "entry": entry, "qty": 1 if symbol.startswith("USD") else 1 / entry}
    return fill, portfolio.usd_pnl(unit, fill, bid, ask)


def replay(data, btc, *, screened=True, steps=None, target_atr=None, trail_atr=None, settle=False):
    """Optional exit experiments are isolated from the default evidence replay."""
    symbol, frame, rows = data["symbol"], data["frame"], data["rows"]
    step = live.T[frame] * 60
    crypto = symbol in live.coins
    held = {}
    trades = []
    blocked = 0
    checked = 0
    first = None
    last_bar = None
    if steps is None:
        steps = decisions(rows, symbol, step, btc)
    for i, buys, sells, atr in steps:
        bar = rows[i]
        last_bar = bar
        ts, op = bar[:2]
        if atr is not None:
            checked += 1
            first = first or ts
            for agent in buys:
                if agent in held:
                    continue
                position = enter(symbol, ts, op, rows[i - 1][4], atr, crypto)
                if position:
                    if screened:
                        close = rows[i - 1][4]
                        check = (
                            entry_costs.crypto_check(op, close, atr)
                            if crypto
                            else entry_costs.market_check(
                                op * (1 - HALF_SPREAD), op * (1 + HALF_SPREAD), close, atr
                            )
                        )
                        if not check["passed"]:
                            blocked += 1
                            continue
                    position["condition"] = condition([r[4] for r in rows[i - 21 : i]])
                    if target_atr is not None:
                        position["target"] = position["entry"] + target_atr * atr
                    if trail_atr is not None:
                        position["distance"] = trail_atr * atr
                    held[agent] = position
        for agent, p in list(held.items()):
            result = outcome(p, bar, step, agent in sells, crypto)
            if result is None:
                # The high becomes known only after the old stop has been checked.
                # The new stop applies from the next bar and can only tighten.
                if trail_atr is not None:
                    high_bid = bar[2] * (1 if crypto else 1 - HALF_SPREAD)
                    previous = p["stop"]
                    p["stop"] = max(previous, high_bid - p["distance"])
                    if p["stop"] > previous:
                        p["trailed"] = True
                continue
            end, bid, why = result
            if why == "Stop" and p.get("trailed"):
                why = "Trailing stop"
            fill, net = net_return(symbol, p["entry"], bid)
            trades.append(
                [agent, p["condition"], p["ts"], end, round(net, 10), why, p["entry"], fill]
            )
            del held[agent]
    if settle and last_bar is not None:
        for agent, p in held.items():
            bid = last_bar[4] * (1 if crypto else 1 - HALF_SPREAD)
            fill, net = net_return(symbol, p["entry"], bid)
            trades.append(
                [
                    agent,
                    p["condition"],
                    p["ts"],
                    last_bar[0] + step,
                    round(net, 10),
                    "Period end",
                    p["entry"],
                    fill,
                ]
            )
        held.clear()
    return {
        "symbol": symbol,
        "frame": frame,
        "group": portfolio.ASSETS.get(symbol, "Crypto"),
        "start": data["start"],
        "first": first,
        "until": (last_bar if last_bar is not None else rows[-1])[0] + step,
        "bars": len(rows),
        "tested": checked,
        "blocked": blocked,
        "unfinished": [[agent, p["condition"]] for agent, p in held.items()],
        "trades": trades,
        "labels": data["labels"],
    }


def compare(data, btc):
    # Replay twice. A rejected signal can free a slot for a later trade, so
    # filtering a list of completed trades would produce misleading results.
    rows, symbol, frame = data["rows"], data["symbol"], data["frame"]
    steps = list(decisions(rows, symbol, live.T[frame] * 60, btc))
    baseline = replay(data, btc, screened=False, steps=steps)
    result = replay(data, btc, steps=steps)
    result["baseline"] = baseline["trades"]
    result["baselineUnfinished"] = baseline["unfinished"]
    return result


def main():
    jobs = list(history.jobs())
    btc = {}
    series = []
    for i, (symbol, frame, start, _) in enumerate(jobs):
        if symbol in live.coins and frame not in btc:
            btc[frame] = btc_gate(load_series("BTC", frame, start)["rows"])
        data = load_series(symbol, frame, start)
        series.append(compare(data, btc.get(frame, {})))
        if (i + 1) % 30 == 0:
            print("Replayed", i + 1, "of", len(jobs), flush=True)
    report = {
        "version": 1,
        "series": series,
        "spread": 2 * HALF_SPREAD,
        "screen": entry_costs.VERSION,
    }
    tmp = REPORT.with_suffix(".tmp")
    tmp.write_text(
        "window.backtestData=" + json.dumps(report, allow_nan=False, separators=(",", ":")),
        encoding="utf8",
    )
    tmp.replace(REPORT)
    for group in [*portfolio.GROUPS, "Crypto"]:
        items = [s for s in series if s["group"] == group]
        print(
            group,
            len(items),
            "series,",
            sum(s["bars"] for s in items),
            "bars,",
            sum(len(s["trades"]) for s in items),
            "closed",
        )


if __name__ == "__main__":
    main()
