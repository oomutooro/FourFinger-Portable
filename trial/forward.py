"""Independent, two-sided paper studies on the worker's accepted observations.

This module has no broker, feed or notification client. It owns no primary positions.
"""

import itertools
import json
from dataclasses import dataclass
from math import isfinite

import entry_costs
import entry_lab
from diagnostics import worker_log
from discipline import ema_aligned
from portfolio import ASSETS, FRAMES, stock_session
from risk_snapshot import risk_tape
from rules import names
from timeframe_review import LOWER, review_bar

VERSION = 1
NOTIONAL = 100.0
QUALITY = ("momentum", "guarded")
TRAILING = {"trail", "crossTrail", "stack", "confirmed", *QUALITY}
PARTNER = {"M5": "M15", "M15": "M30", "M30": "H1", "H1": "M30"}


@dataclass(frozen=True)
class Tick:
    at: int
    bid: float
    ask: float
    crypto: bool = False

    @property
    def fee(self):
        return entry_costs.CRYPTO_FEE if self.crypto else 0

    @property
    def slip(self):
        return entry_costs.CRYPTO_SLIP if self.crypto else entry_costs.MARKET_SLIP

    def fill(self, side):
        return (self.ask if side == 1 else self.bid) * (1 + side * self.slip)


def ema(rows, length):
    # Crypto snapshots retain the worker's longer warmup for EMA 20 and 50.
    column = {50: 5, 20: 6}.get(length)
    if column and all(len(row) > column for row in rows):
        return [r[column] for r in rows]
    values = []
    value = rows[0][4]
    for r in rows:
        value += 2 / (length + 1) * (r[4] - value)
        values.append(value)
    return values


def direction(x):
    return 1 if x > 0 else -1 if x < 0 else 0


def crossover(a, b):
    side = direction(a[-1] - b[-1])
    return side if side * (a[-2] - b[-2]) <= 0 else 0


def signals(rows):
    """Fresh crosses, plus continuation after a break in an established trend."""
    fast, slow, medium, long = (ema(rows, n) for n in (5, 8, 20, 50))
    order = [x[-1] for x in (fast, slow, medium, long)]
    side = direction(fast[-1] - slow[-1])
    aligned = side and all(side * (a - b) > 0 for a, b in itertools.pairwise(order))
    slope = direction(long[-1] - long[-6])
    level = rows[-2][2 if side == 1 else 3]
    if not aligned:
        status = "Mixed EMA order"
    elif slope != side:
        status = "Waiting for EMA 50 slope"
    elif side * (rows[-1][4] - level) <= 0:
        status = "Waiting for prior high break" if side > 0 else "Waiting for prior low break"
    else:
        status = "Higher close through high" if side > 0 else "Lower close through low"
    stack = side if aligned and slope == side and side * (rows[-1][4] - level) > 0 else 0
    fast_cross = crossover(fast, slow)
    slow_cross = crossover(medium, long)
    return {
        "ema": order,
        "bias": side if aligned else 0,
        "status": status,
        "signals": {
            "cross": fast_cross,
            "crossTrail": fast_cross,
            "slow": slow_cross,
            "stack": stack,
        },
        "exit": {
            "cross": side,
            "crossTrail": side,
            "slow": direction(medium[-1] - long[-1]),
            "stack": side,
        },
    }


def new_book(primary):
    return {
        "version": VERSION,
        "trial": primary["start"],
        "end": primary["end"],
        "start": primary["at"],
        "at": 0,
        "done": False,
        "series": {},
        "closed": [],
    }


def new_series(symbol, frame):
    return {
        "symbol": symbol,
        "frame": frame,
        "end": 0,
        "bars": 0,
        "pos": {},
        "results": {},
        "events": [],
    }


def event(series, now, rule, side, kind, why, **values):
    item = dict(at=now, rule=rule, side=side, kind=kind, why=why, **values)
    series["events"] = (series["events"] + [item])[-16:]


def stats(series, rule):
    return series["results"].setdefault(
        rule, {"n": 0, "wins": 0, "net": 0, "shorts": 0, "shortNet": 0, "blocked": 0}
    )


def measure(p, tick):
    """Mark at the executable exit side, with fees on both legs and USD conversion."""
    side = p["side"]
    fill = tick.fill(-side)
    change = side * (fill - p["entry"]) - tick.fee * (fill + p["entry"])
    pnl = change * p["qty"]
    if p["symbol"].startswith("USD"):
        pnl /= tick.ask if pnl >= 0 else tick.bid
    p.update(mark=tick.ask if side < 0 else tick.bid, marked=tick.at, fill=fill, pnl=pnl)


def entry_block(symbol, frame, tick, rows, now, atr, side, gate, btc):
    if gate:
        return gate
    end = rows[-1][0] + FRAMES[frame] * 60
    if now - end > (45 if tick.crypto else 90):
        return "Late scan"
    if ASSETS.get(symbol) == "Stock CFDs" and not (stock_session(now) and stock_session(end - 1)):
        return "Outside US session"
    if tick.crypto and btc != side:
        return "BTC trend disagrees" if btc else "BTC trend unavailable"
    close = rows[-1][4]
    if tick.crypto:
        costs = entry_costs.crypto_check(tick.bid, close, atr, short=side < 0)
    else:
        if abs((tick.bid + tick.ask) / 2 - close) > atr:
            return "Price moved beyond 1 ATR"
        costs = entry_costs.market_check(tick.bid, tick.ask, close, atr, short=side < 0)
    if not costs["passed"]:
        return costs["reason"]
    entry = tick.fill(side)
    stop = entry - side * 2 * atr
    target = entry + side * 3 * atr
    if (
        stop <= 0
        or (not tick.crypto and target <= 0)
        or side * ((tick.bid if side > 0 else tick.ask) - stop) <= 0
    ):
        return "Invalid protective levels"
    return ""


def open_trade(series, slot, rule, agent, side, tick, atr, now):
    entry = tick.fill(side)
    symbol = series["symbol"]
    p = {
        "symbol": symbol,
        "frame": series["frame"],
        "rule": rule,
        "agent": agent,
        "side": side,
        "entry": entry,
        "opened": now,
        "signal": series["end"],
        "qty": NOTIONAL if symbol.startswith("USD") else NOTIONAL / entry,
        "distance": 2 * atr,
        "stop": entry - side * 2 * atr,
        "target": None if tick.crypto else entry + side * 3 * atr,
    }
    measure(p, tick)
    series["pos"][slot] = p
    event(series, now, rule, side, "open", agent, price=entry)


def close_trade(book, series, slot, reason):
    p = series["pos"].pop(slot)
    now = book["at"]
    book["closed"].append(dict(**p, closed=now, reason=reason))
    rule, side = p["rule"], p["side"]
    if "scaleTest" in p:
        test = p["scaleTest"]
        comparison = series.setdefault("scaling", {"n": 0, "adds": 0, "base": 0, "staged": 0})
        comparison["n"] += 1
        comparison["adds"] += int("entry" in test)
        comparison["base"] += p["pnl"]
        comparison["staged"] += 0.5 * p["pnl"] + test["pnl"]
    if rule == "guarded" and reason in ("Stop", "Trailing stop") and p["pnl"] < 0:
        series.setdefault("pausedUntil", {})[str(side)] = now + 3 * FRAMES[p["frame"]] * 60
    result = stats(series, rule)
    result["n"] += 1
    result["wins"] += int(p["pnl"] > 0)
    result["net"] += p["pnl"]
    if side < 0:
        result["shorts"] += 1
        result["shortNet"] += p["pnl"]
    event(series, now, rule, side, "close", reason, price=p["fill"], pnl=p["pnl"])


def shadow_scale(p, tick, exiting):
    """Compare identical exits using half size and one optional add within the budget."""
    test = p["scaleTest"]
    side = p["side"]
    if "entry" not in test:
        if exiting or side * (p["mark"] - p["entry"]) < p["distance"] / 2:
            return
        fill = tick.fill(side)
        half = NOTIONAL / 2 if p["symbol"].startswith("USD") else NOTIONAL / (2 * fill)
        risk_qty = p["qty"] * p["distance"] / (2 * abs(fill - p["stop"]))
        test.update(entry=fill, qty=min(half, risk_qty), added=tick.at)
    leg = dict(p, entry=test["entry"], qty=test["qty"])
    measure(leg, tick)
    test["pnl"] = leg["pnl"]


def exit_reason(p, now, crypto, risk, signal, exits):
    side = p["side"]
    if side * (p["mark"] - p["stop"]) <= 0:
        return "Trailing stop" if p.get("trailed") else "Stop"
    if risk:
        return "Risk limit"
    if p["target"] is not None and side * (p["mark"] - p["target"]) >= 0:
        return "Target"
    if not crypto and now - p["opened"] >= 12 * FRAMES[p["frame"]] * 60:
        return "Time limit"
    if signal:
        if p["rule"] in ("current", "trail"):
            if exits.get(p["agent"]):
                return "Strategy exit"
        elif signal["exit"].get(p["rule"], signal["exit"]["stack"]) == -side:
            return "EMA reversal"
    return ""


def tighten(p, rows, tick):
    # Only use bars entirely after the observed fill. Never test this new level
    # against earlier prices or assume an intrabar fill between snapshots.
    if p["rule"] not in TRAILING or rows[-1][0] < p["opened"]:
        return
    side = p["side"]
    half = (tick.ask - tick.bid) / 2
    extreme = rows[-1][2 if side > 0 else 3] - side * half
    candidate = extreme - side * p["distance"]
    if side * (candidate - p["stop"]) > 0:
        p.update(stop=candidate, trailed=True)


def confirmation(rows, other, frame, end, side, atr, crypto):
    """Use only the last completed companion bar available at the decision boundary."""
    partner = PARTNER[frame]
    step = FRAMES[partner] * 60
    bars = (other or {}).get("candles", [])
    if crypto:
        bars = bars[:-1]
    if len(bars) < 55 or bars[-1][0] + step != end // step * step:
        return partner + " unavailable"
    medium, slow = ema(bars, 20), ema(bars, 50)
    if side * (medium[-1] - slow[-1]) <= 0 or side * (slow[-1] - slow[-6]) <= 0:
        return partner + " trend disagrees"
    if abs(rows[-1][4] - ema(rows, 20)[-1]) > 1.5 * atr:
        return "Extended beyond 1.5 ATR"
    closes = [r[4] for r in rows[-21:]]
    distance = sum(abs(a - b) for a, b in itertools.pairwise(closes))
    if not distance or side * (closes[-1] - closes[0]) < 0.30 * distance:
        return "Choppy or opposing trend"
    return ""


def momentum_check(rows, side):
    """MACD direction and Wilder RSI on the same completed bars as the EMA setup."""
    closes = [r[4] for r in rows]
    changes = [b - a for a, b in itertools.pairwise(closes)]
    gain = sum(max(d, 0) for d in changes[:14]) / 14
    loss = sum(max(-d, 0) for d in changes[:14]) / 14
    for d in changes[14:]:
        gain = (13 * gain + max(d, 0)) / 14
        loss = (13 * loss + max(-d, 0)) / 14
    rsi = 100 * gain / (gain + loss) if gain + loss else 50
    if not 0 < side * (rsi - 50) < 20:
        return f"RSI {rsi:.1f} outside momentum band"
    macd = signal = 0.0
    for fast, slow in zip(ema(rows, 12), ema(rows, 26)):
        macd = fast - slow
        signal += 0.2 * (macd - signal)
    return "" if side * (macd - signal) > 0 else "MACD momentum disagrees"


def breakout_check(rows, side):
    prior = rows[-21:-1]
    level = max(side * r[2 if side > 0 else 3] for r in prior)
    if side * rows[-1][4] <= level:
        return "Inside prior 20-bar range"
    if sum(side * (r[4] - r[1]) > 0 for r in rows[-20:]) < 12:
        return "Fewer than 12 directional candles"
    return ""


def observe(book, series, tick, data, risk=False, gate="", btc=0, other=None):
    """Manage exits every fresh tick, evaluate entries once per new candle."""
    symbol, frame, now = series["symbol"], series["frame"], book["at"]
    step = FRAMES[frame] * 60
    if risk:
        for p in series["pos"].values():
            p["pending"] = True
    if not tick or not (
        0 < tick.bid <= tick.ask and isfinite(tick.ask) and 0 <= now - tick.at <= 75
    ):
        return
    if series.get("tick", 0) > tick.at:
        return
    series["tick"] = tick.at
    rows = (data or {}).get("candles", [])
    if tick.crypto:
        rows = rows[:-1]
    end = rows[-1][0] + step if rows else 0
    atr = (data or {}).get("atr")
    fresh = (
        len(rows) >= 55
        and end == now // step * step
        and end <= tick.at
        and end > series["end"]
        and rows[-3][0] == end - 3 * step
        and rows[-2][0] == end - 2 * step
        and atr
        and isfinite(atr)
        and atr > 0
    )
    signal = None
    buys = []
    exits = {}
    if fresh:
        signal = signals(rows)
        if tick.crypto:
            buys = [name for name, on in zip(names, data["buy"]) if on]
            exits = dict(zip(names, data["sell"]))
        else:
            buys = [name for name, flags in data["checks"].items() if all(flags)]
            exits = data["exits"]
    exited = set()
    for slot, p in list(series["pos"].items()):
        # A newly closed bar can affect the stop only from its close onwards.
        if signal:
            tighten(p, rows, tick)
        why = ""
        if tick.at > p["marked"]:
            measure(p, tick)
            why = exit_reason(p, now, tick.crypto, p.get("pending"), signal, exits)
            if "scaleTest" in p:
                shadow_scale(p, tick, bool(why))
        if why:
            close_trade(book, series, slot, why)
            if why != "EMA reversal":
                exited.add(slot)
    if not signal:
        return
    series.update(end=end, ema=signal["ema"], bias=signal["bias"], status=signal["status"])
    if end < book["start"]:
        series["decision"] = "Waiting for first new close"
        return
    series["bars"] += 1
    series["decision"] = signal["status"]
    candidates = [(k, k, side) for k, side in signal["signals"].items() if side]
    if signal["signals"]["stack"] and end >= book.get("confirmedStart", book["start"]):
        candidates.append(("confirmed", "confirmed", signal["signals"]["stack"]))
    series["confirmation"] = "Waiting for four EMA setup"
    if end >= book.get("qualityStart", book["start"]):
        for variant in QUALITY:
            series[variant] = "Waiting for four EMA setup"
            if signal["signals"]["stack"]:
                candidates.append((variant, variant, signal["signals"]["stack"]))
    candidates.extend((rule, name, 1) for name in buys for rule in ("current", "trail"))
    for rule, agent, side in candidates:
        if rule in book.get("pausedStudies", {}):
            continue
        slot = rule + ":" + agent
        if slot in series["pos"]:
            if rule in QUALITY:
                series[rule] = "Already in this trend"
            if rule == "confirmed":
                series["confirmation"] = "Already in this trend"
            if rule == "stack":
                series["decision"] = "Already in this trend"
            continue
        reason = (
            "Just exited"
            if slot in exited
            else entry_block(
                symbol, frame, tick, rows, now, atr, side, "Risk limit" if risk else gate, btc
            )
        )
        if rule in QUALITY:
            if rule == "guarded" and now < series.get("pausedUntil", {}).get(str(side), 0):
                reason = reason or "Cooling down after loss"
            reason = reason or momentum_check(rows, side)
            if rule == "guarded":
                reason = reason or breakout_check(rows, side)
            series[rule] = reason or ("Entered long" if side > 0 else "Entered short")
        if rule == "confirmed":
            reason = reason or confirmation(rows, other, frame, end, side, atr, tick.crypto)
            series["confirmation"] = reason or ("Entered long" if side > 0 else "Entered short")
        if reason:
            stats(series, rule)["blocked"] += 1
            event(series, now, rule, side, "skip", reason)
        else:
            open_trade(series, slot, rule, agent, side, tick, atr, now)
            if symbol == "XAUUSD" and rule == "cross":
                series["pos"][slot]["emaAligned"] = ema_aligned(rows, side)
            if rule == "stack" and end >= book.get("reviewStart", book["start"]):
                series["pos"][slot]["scaleTest"] = {"pnl": 0.0}
        if rule == "stack":
            series["decision"] = reason or ("Entered long" if side > 0 else "Entered short")


def forecast_price(tick):
    """Use the screening spread for crypto forecasts where the source has only a mark."""
    if not tick.crypto:
        return tick
    half = tick.bid * entry_costs.CRYPTO_SPREAD / 2
    return Tick(tick.at, tick.bid - half, tick.bid + half, True)


def forecast_result(symbol, side, start, finish):
    """Gross midpoint move and net executable P&L on the same $100 allocation."""
    mid = (start.bid + start.ask) / 2
    end = (finish.bid + finish.ask) / 2
    entry = start.fill(side)
    qty = NOTIONAL if symbol.startswith("USD") else NOTIONAL / entry
    position = {"symbol": symbol, "side": side, "entry": entry, "qty": qty}
    measure(position, finish)
    gross = side * (end - mid) * qty
    if symbol.startswith("USD"):
        gross /= end
    return gross, position["pnl"]


def score_returns(totals, symbol, predictions, start, finish):
    """Compare matched opportunities. An abstention contributes zero dollars."""
    if not predictions["lower"] or not predictions["parent"]:
        return
    for key, side in predictions.items():
        r = totals.setdefault(key, {"windows": 0, "n": 0, "wins": 0, "gross": 0., "net": 0.})
        r["windows"] += 1
        if side:
            gross, net = forecast_result(symbol, side, start, finish)
            r["n"] += 1
            r["wins"] += int(net > 0)
            r["gross"] += gross
            r["net"] += net


def price_review(series, tick, now):
    review = series["review"]
    current = review["last"]
    end = current["end"]
    prior = review.pop("priced", None)
    quote = forecast_price(tick)
    timely = end <= tick.at <= now <= end + (45 if tick.crypto else 90)
    if prior:
        if timely and prior["end"] + FRAMES[series["frame"]] * 60 == end:
            score_returns(
                review.setdefault("returns", {}), series["symbol"], prior["predictions"],
                Tick(**prior["quote"]), quote,
            )
        else:
            review["unpriced"] = review.get("unpriced", 0) + 1
    if timely and current["predictions"]["parent"]:
        review["priced"] = {
            "end": end, "quote": vars(quote), "predictions": current["predictions"],
        }


def advance(book, view, crypto):
    primary = view if crypto else view["book"]
    if (book["version"], book["trial"], book["end"]) != (VERSION, primary["start"], primary["end"]):
        raise ValueError("Different forward study or trial. Preserving its file.")
    now = primary["at"]
    if book["done"] or now < book["at"] or (now == book["at"] and not primary["done"]):
        return
    book["at"] = now
    book.setdefault("confirmedStart", now)
    book.setdefault("qualityStart", now)
    book.setdefault("reviewStart", now)
    book.setdefault("returnStart", now)
    book.setdefault("labStart", now)
    if primary["done"] or now >= primary["end"]:
        for series in book["series"].values():
            for slot in list(series["pos"]):
                close_trade(book, series, slot, "Trial ended at last mark")
        book["done"] = True
        return
    monitor = view.get("monitor", {})
    for frame in FRAMES:
        pairs = monitor.get("markets", {}).get(frame, {})
        if crypto:
            reference = pairs.get("BTC")
            btc = (
                direction(reference["candles"][-2][4] - reference["slow"])
                if reference and reference.get("slow")
                else 0
            )
            symbols = monitor.get("coins", [])
            account = primary["books"][frame]
            gate = "News veto" if primary.get("veto") else ""
            if frame in primary.get("frozen", []):
                gate = "Frozen"
        else:
            symbols = view["assets"]
            account = primary
            btc = 0
            gate = ""
        risk = account.get("halt", False) or account.get("pause", False)
        for symbol in symbols:
            tick = None
            if crypto:
                data = pairs.get(symbol)
                quote = monitor["markets"].get("M1", {}).get(symbol) or data
                if quote:
                    tick = Tick(now, quote["mark"], quote["mark"], True)
            else:
                q = view["assets"][symbol]
                data = q["bars"].get(frame)
                if q["status"] == "Fresh":
                    tick = Tick(q["ts"], q["bid"], q["ask"])
            series = book["series"].setdefault(symbol + ":" + frame, new_series(symbol, frame))
            partner = PARTNER[frame]
            other = (
                monitor.get("markets", {}).get(partner, {}).get(symbol)
                if crypto
                else view["assets"][symbol]["bars"].get(partner)
            )
            before = series["end"]
            observe(book, series, tick, data, risk, gate, btc, other)
            if data and series["end"] > before and series["end"] >= book["reviewStart"]:
                lower = LOWER[frame]
                if crypto:
                    child = monitor["markets"].get(lower, {}).get(symbol, {})
                    rows = child.get("candles", [])[:-1]
                elif lower == "M1":
                    rows = view["assets"][symbol].get("minutes", [])
                else:
                    rows = view["assets"][symbol]["bars"].get(lower, {}).get("candles", [])
                review_bar(series, data, rows, crypto)
                if tick and series["end"] >= book["returnStart"]:
                    price_review(series, tick, now)
                    if series["end"] >= book["labStart"]:
                        history = data["candles"][:-1] if crypto else data["candles"]
                        entry_lab.observe(
                            series, history, forecast_price(tick), now, forecast_result, crypto
                        )


def attach(view, path, *, crypto):
    """Atomic per-source checkpoints. The existing accounts are read-only here."""
    primary = view if crypto else view["book"]
    book = json.loads(path.read_text("utf8")) if path.exists() else new_book(primary)
    if primary.get("policy"):
        book.setdefault("pausedStudies", {}).setdefault("crossTrail", primary["at"])
    advance(book, view, crypto)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(book, allow_nan=False, separators=(",", ":")), encoding="utf8")
    tmp.replace(path)
    view["parallel"] = {k: v for k, v in book.items() if k != "closed"}
    # Minimal realized fills for the dashboard's independent sizing replay.
    view["parallel"]["riskTape"] = risk_tape(book)
    try:
        import learning

        source = "crypto" if crypto else "markets"
        learning.attach(view, path.with_name(f"learning-{source}.json"), crypto)
    except Exception:  # noqa: BLE001 - diagnostics must never prevent account publication
        worker_log("learning-errors.log").exception("Signal review failed")
        view["learning_error"] = True
    try:
        view["parallel"]["ranks"] = entry_lab.daily_report(
            primary, book, crypto, path.parent / "reports" / "daily"
        )
        view["parallel"]["reportDay"] = entry_lab.day(primary["at"])
    except (OSError, KeyError, ValueError, TypeError, ArithmeticError):
        worker_log("daily-errors.log").exception("Daily paper report unavailable")
        view["parallel"]["reportError"] = True
