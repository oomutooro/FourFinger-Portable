"""Isolated research on published quotes. Never writes positions or emits orders."""

import json
from datetime import datetime
from itertools import pairwise
from math import isfinite
from statistics import StatisticsError, correlation
from zoneinfo import ZoneInfo

import zone_watch
from conditions import condition
from entry_lab import levels
from forward import Tick, entry_block, forecast_price, forecast_result, measure
from portfolio import FRAMES, GROUPS
from timeframe_review import votes

STEPS = {"M1": 60, **{k: v * 60 for k, v in FRAMES.items()}}
LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")


def session(ts):
    london = 8 <= datetime.fromtimestamp(ts, LONDON).hour < 17
    ny = 8 <= datetime.fromtimestamp(ts, NEW_YORK).hour < 17
    if london and ny:
        return "Overlap"
    return "London" if london else "New York" if ny else "Other"


def reaction(rows, atr):
    """Use levels known before the signal candle, then inspect its completed range."""
    prev = rows[-2][4]
    zones = levels(rows[:-1], prev)
    _, _, hi, lo, close = rows[-1][:5]
    floor = zones["support"] or min(r[3] for r in rows[-21:-1])
    ceiling = zones["resistance"] or max(r[2] for r in rows[-21:-1])
    if ceiling is not None and close > ceiling:
        return "Resistance break", 1
    if floor is not None and close < floor:
        return "Support break", -1
    bounced = floor is not None and lo <= floor + atr * 0.15 and close > prev
    rejected = ceiling is not None and hi >= ceiling - atr * 0.15 and close < prev
    if bounced or rejected:
        return ("Support bounce", 1) if bounced else ("Resistance rejection", -1)
    return "No reaction", 0


def route(agent, side, regime, rows, atr):
    if regime == "Unknown":
        return "Unclear market"
    if agent in ("Range reversal", "bounce"):
        return "" if regime == "Range" else "Reversal outside range"
    if agent in ("trend", "MACD", "Pullback"):
        return (
            "" if regime == ("Rising" if side > 0 else "Falling") else "Trend mismatch"
        )
    # The source Squeeze signal already checks compression and expanding width.
    if agent in ("Squeeze", "breakout"):
        _, op, hi, lo, close = rows[-1][:5]
        if hi - lo < atr or side * (close - op) <= 0:
            return "Weak expansion"
        if agent == "breakout":
            level = max(side * r[2 if side > 0 else 3] for r in rows[-21:-1])
            if side * close - level < 0.1 * atr:
                return "Shallow breakout"
        return ""
    return "Unclassified signal"


def returns(rows, now):
    last = rows[-31:]
    if len(last) < 31 or last[-1][0] + 300 != now // 300 * 300:
        return []
    if any(b[0] - a[0] != 300 for a, b in pairwise(last)):
        return []
    return [b[4] / a[4] - 1 for a, b in pairwise(last)]


def exposure(active, symbol, side, histories):
    """One position per symbol and at most two co-moving positions per direction."""
    cluster = 0
    for other in active:
        if symbol == other["symbol"]:
            return "Symbol already selected"
        try:
            rho = correlation(
                histories.get(symbol, []), histories.get(other["symbol"], [])
            )
        except StatisticsError:
            return "Correlation unavailable"
        if rho * side * other["side"] >= 0.70:
            cluster += 1
    return "Correlation cap" if cluster >= 2 else ""


def context(view, symbol, frame, crypto):
    if crypto:
        data = view.get("monitor", {}).get("markets", {}).get(frame, {}).get(symbol, {})
        return data, data.get("candles", [])[:-1]
    data = view["assets"][symbol]["bars"].get(frame, {})
    return data, data.get("candles", [])


def quote(view, symbol, crypto, now):
    if crypto:
        data, rows = context(view, symbol, "M1", True)
        if not rows or rows[-1][0] + 60 != now // 60 * 60:
            return None
        price = data["mark"]
        return Tick(now, price, price, True) if isfinite(price) and price > 0 else None
    q = view["assets"].get(symbol, {})
    if (
        q.get("status") == "Fresh"
        and 0 <= now - q["ts"] <= 75
        and 0 < q["bid"] <= q["ask"]
    ):
        return Tick(q["ts"], q["bid"], q["ask"])
    return None


def attribution(calls, side):
    return {
        "support": [k for k, v in calls.items() if v == side],
        "oppose": [k for k, v in calls.items() if v == -side],
    }


def track_primary(book, view, primary, crypto):
    now = primary["at"]
    for f, account in (primary["books"] if crypto else {"": primary}).items():
        closed = [p for p in account.get("closed", []) if p["exit_time"] > book["at"]]
        for p in [*account.get("pos", {}).values(), *closed]:
            frame = f or p["frame"]
            symbol, side = p["symbol"], p.get("side", 1)
            key = f"{symbol}/{frame}/{p['entry_time']}"
            ended = "exit_time" in p
            rec = book["open"].get(key)
            if rec is None:
                data, rows = context(view, symbol, frame, crypto)
                complete = p["entry_time"] == now and bool(rows)
                calls = votes(data, crypto) if complete else {}
                rec = {
                    "symbol": symbol,
                    "frame": frame,
                    "agent": p["agent"],
                    "side": side,
                    "entry": p["entry_time"],
                    "session": session(p["entry_time"]),
                    "regime": p.get("condition", "Unknown"),
                    "partial": not complete,
                    "samples": 0,
                    "best": 0.0,
                    "worst": 0.0,
                    "bestAt": None,
                    **attribution(calls, side),
                }
                book["open"][key] = rec
            tick = quote(view, symbol, crypto, now)
            if ended:
                if "waitQuote" in rec and not rec["partial"]:
                    delayed = Tick(**rec["waitQuote"])
                    fill = delayed.fill(side)
                    qty = (
                        p["qty"]
                        if symbol.startswith("USD")
                        else p["qty"] * p["entry"] / fill
                    )
                    change = side * (p["exit"] - fill) - delayed.fee * (
                        p["exit"] + fill
                    )
                    if not symbol.startswith("USD"):
                        rec["waitNet"] = change * qty
                    elif tick:
                        rec["waitNet"] = (
                            change * qty / (tick.ask if change >= 0 else tick.bid)
                        )
                value = p["pnl"]
                at = p["exit_time"]
            elif tick and tick.at >= p["entry_time"] and tick.at > rec.get("at", 0):
                mark = dict(p, side=side)
                measure(mark, tick)
                value, at = mark["pnl"], tick.at
            else:
                continue
            if at - rec.get("at", p["entry_time"]) > 150:
                rec["partial"] = True
            if ended:
                rec.update(
                    best=max(rec["best"], value),
                    worst=min(rec["worst"], value),
                    exit=at,
                    reason=p["exit_reason"],
                    net=value,
                    earlier=rec["samples"] > 0 and rec["maxMark"] > value,
                    giveback=max(0.0, rec.get("maxMark", value) - value),
                )
                book["closed"].append(book["open"].pop(key))
                continue
            if not rec["samples"] or value > rec["maxMark"]:
                rec.update(maxMark=value, bestAt=at)
            rec.update(
                at=at,
                samples=rec["samples"] + 1,
                mark=value,
                best=max(rec["best"], value),
                worst=min(rec["worst"], value),
            )
            delta = at - p["entry_time"]
            if 60 <= delta <= 150 and "firstMove" not in rec:
                rec["firstMove"] = value
            if STEPS[frame] <= delta < STEPS[frame] + 90 and "oneBar" not in rec:
                rec["oneBar"] = value
                rec["waitQuote"] = vars(tick)


def update_pending(book, quotes, now, done):
    active = []
    for p in book["pending"]:
        tick = quotes.get(p["symbol"])
        if done or now > p["due"] + (45 if p["crypto"] else 90):
            book["missed"] += 1
            continue
        if not tick or tick.at < p["due"]:
            active.append(p)
            continue
        finish = forecast_price(tick)
        entry = Tick(**p["quote"])
        net = forecast_result(p["symbol"], p["side"], entry, finish)[1]
        age = p["age"] + 1
        if age == 1:
            p["one"] = net
            p["delayed"] = vars(finish)
        if age == 3:
            delayed = Tick(**p.pop("delayed"))
            p["lateNet"] = forecast_result(p["symbol"], p["side"], delayed, finish)[1]
            p.update(net=net, closed=now)
            book["resolved"].append(p)
        else:
            p.update(age=age, due=p["due"] + STEPS[p["frame"]])
            active.append(p)
    book["pending"] = active


def decide(book, view, primary, crypto, quotes):
    now = primary["at"]
    histories = (
        {s: returns(context(view, s, "M5", True)[1], now) for s in quotes}
        if crypto
        else {}
    )
    active = {
        k: [p for p in book["pending"] if not p[k]] for k in ("selected", "noBTC")
    }
    for frame in FRAMES:
        step = STEPS[frame]
        end = now // step * step
        if end < book["start"] or now - end > (45 if crypto else 90):
            continue
        account = primary["books"][frame] if crypto else primary
        gate = "Risk limit" if account.get("halt") or account.get("pause") else ""
        btc = 0
        if crypto:
            ref, btc_rows = context(view, "BTC", frame, True)
            if btc_rows and btc_rows[-1][0] + step == end and ref.get("slow"):
                btc = 1 if btc_rows[-1][4] > ref["slow"] else -1
            if frame in primary.get("frozen", []) or primary.get("veto"):
                gate = "Frozen or news veto"
        for symbol, tick in quotes.items():
            key = f"{symbol}:{frame}"
            if not tick or tick.at < end or book["seen"].get(key, 0) >= end:
                continue
            data, rows = context(view, symbol, frame, crypto)
            atr = data.get("atr")
            if not atr or atr <= 0 or len(rows) < 51 or rows[-1][0] + step != end:
                continue
            book["seen"][key] = end
            regime = condition([r[4] for r in rows[-21:]])
            calls = votes(data, crypto)
            metal = symbol in GROUPS["Metals"]
            pattern, bias = reaction(rows, atr) if metal else ("", 0)
            book["latest"][key] = {
                "end": end,
                "regime": regime,
                "pattern": pattern,
                "session": session(end),
                "decisions": [],
            }
            for agent, side in calls.items():
                if not side:
                    continue
                base = entry_block(
                    symbol, frame, tick, rows, now, atr, side, gate, side
                )
                btc_gate = "BTC disagrees" if crypto and side != btc else ""
                evidence = attribution(calls, side)
                veto = route(agent, side, regime, rows, atr)
                if evidence["oppose"]:
                    veto = "Conflicting signals"
                if metal and not veto:
                    zones = levels(rows, tick.bid if side < 0 else tick.ask)
                    wall = zones["resistance" if side > 0 else "support"]
                    if bias == -side:
                        veto = "Opposing level reaction"
                    elif (
                        wall is not None
                        and abs(wall - (tick.bid if side < 0 else tick.ask)) < atr
                    ):
                        veto = "Level within 1 ATR"
                if rows[-21][0] != end - 21 * step:
                    veto = "Candle gap"
                p = {
                    "symbol": symbol,
                    "frame": frame,
                    "side": side,
                    "agent": agent,
                    "end": end,
                    "due": end + step,
                    "age": 0,
                    "crypto": crypto,
                    "quote": vars(forecast_price(tick)),
                    "regime": regime,
                    "session": session(end),
                    "pattern": pattern,
                    **evidence,
                    "baseline": base or btc_gate,
                    "routed": base or btc_gate or veto,
                    "unfiltered": base,
                    "routeReason": veto,
                }
                for arm, held in active.items():
                    reason = base or (btc_gate if arm == "selected" else "") or veto
                    if not reason and crypto:
                        reason = exposure(held, symbol, side, histories)
                    p[arm] = reason
                    if not reason:
                        held.append(p)
                book["pending"].append(p)
                book["latest"][key]["decisions"].append(
                    f"{agent} {'long' if side > 0 else 'short'} · {p['selected'] or 'Selected'}"
                )


def advance(book, view, crypto):
    primary = view if crypto else view["book"]
    if (book["trial"], book["end"]) != (primary["start"], primary["end"]):
        raise ValueError("Learning ledger belongs to another trial")
    now = primary["at"]
    if now <= book["at"] and not (primary["done"] and not book.get("done")):
        return
    track_primary(book, view, primary, crypto)
    symbols = view.get("monitor", {}).get("coins", []) if crypto else view["assets"]
    quotes = {s: quote(view, s, crypto, now) for s in symbols}
    update_pending(book, quotes, now, primary["done"])
    zone_watch.advance(book, view, primary, crypto, quotes, context)
    if not primary["done"]:
        decide(book, view, primary, crypto, quotes)
    book["at"] = now
    book["done"] = primary["done"]


def new_book(primary):
    return {
        "trial": primary["start"],
        "start": primary["at"],
        "end": primary["end"],
        "at": primary["at"] - 1,
        "seen": {},
        "latest": {},
        "pending": [],
        "missed": 0,
        "resolved": [],
        "closed": [],
        "open": {},
    }


def attach(view, path, crypto):
    primary = view if crypto else view["book"]
    book = json.loads(path.read_text("utf8")) if path.exists() else new_book(primary)
    advance(book, view, crypto)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(book, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )
    tmp.replace(path)
    view["learning"] = {k: v for k, v in book.items() if k != "seen"}
