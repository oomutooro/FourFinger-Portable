"""Minute-sampled research entries. No account or order APIs."""

from itertools import pairwise
from math import isfinite

from entry_costs import crypto_check, market_check
from forward import Tick, forecast_price, forecast_result
from portfolio import ASSETS, FRAMES, stock_session


def zones(rows):
    if len(rows) < 20:
        return None
    bars = rows[-20:]
    lo, hi = min(r[3] for r in bars), max(r[2] for r in bars)
    atr = sum(max(b[2], a[4]) - min(b[3], a[4]) for a, b in pairwise(bars[-15:])) / 14
    if not isfinite(atr) or atr <= 0 or lo <= 0.5 * atr or hi - lo <= 0.7 * atr:
        return None
    return {
        "atr": atr,
        "buy": [lo, lo + 0.35 * atr, lo - 0.5 * atr],
        "sell": [hi - 0.35 * atr, hi, hi + 0.5 * atr],
    }


def touch(z, prior, current):
    """A sampled touch followed by a turn inside the same band."""
    for key, side in (("buy", 1), ("sell", -1)):
        low, high, _ = z[key]
        if (
            low <= prior <= high
            and low <= current <= high
            and side * (current - prior) > 0
        ):
            return side
    return 0


def manage(watch, symbol, tick, now, risk):
    p = watch["open"].get(symbol)
    if not p or not tick or tick.at <= p["marked"]:
        return
    if tick.at - p["marked"] > 150:
        p["gap"] = True
    p["marked"] = tick.at
    side = p["side"]
    price = tick.bid if side > 0 else tick.ask
    _, p["net"] = forecast_result(symbol, side, Tick(**p["quote"]), tick)
    why = ""
    if side * (price - p["stop"]) <= 0:
        why = "Stop"
    elif risk:
        why = "Risk"
    elif side * (price - p["target"]) >= 0:
        why = "Target"
    elif now >= p["expires"]:
        why = "Time"
    if why:
        p.update(closed=now, reason=why)
        if "wait" in p and not p.get("gap"):
            _, p["waitNet"] = forecast_result(symbol, side, Tick(**p["wait"]), tick)
        watch["closed"].append(watch["open"].pop(symbol))
    elif "wait" not in p and p["boundary"] <= tick.at <= now <= p["boundary"] + 90:
        p["wait"] = vars(tick)


def advance(book, view, primary, crypto, quotes, context):
    now = primary["at"]
    watch = book.setdefault(
        "zones", {"start": now, "open": {}, "closed": [], "series": {}}
    )
    for symbol in set(watch["open"]) | set(quotes):
        raw = quotes.get(symbol)
        if not raw:
            continue
        tick = forecast_price(raw)
        held = watch["open"].get(symbol)
        if held:
            account = primary["books"][held["frame"]] if crypto else primary
            manage(
                watch, symbol, tick, now, account.get("halt") or account.get("pause")
            )
        if primary["done"]:
            continue
        mid = (tick.bid + tick.ask) / 2
        for frame, minutes in FRAMES.items():
            step = minutes * 60
            _, rows = context(view, symbol, frame, crypto)
            end = now // step * step
            if not rows or rows[-1][0] + step != end or tick.at < end:
                continue
            z = zones(rows)
            if not z:
                continue
            s = watch["series"].setdefault(symbol + ":" + frame, {})
            if tick.at <= s.get("at", 0):
                continue
            same = s.get("end") == end and tick.at - s["at"] <= 150
            side = touch(z, s["mid"], mid) if same else 0
            s.update(at=tick.at, end=end, mid=mid, status="Watching")
            if held or symbol in watch["open"]:
                s["status"] = (
                    "Position open" if symbol in watch["open"] else "Just exited"
                )
                continue
            if not side:
                if any(z[k][0] <= mid <= z[k][1] for k in ("buy", "sell")):
                    s["status"] = "In zone · waiting for turn"
                continue
            account = primary["books"][frame] if crypto else primary
            if s.get("used") == end:
                s["status"] = "Already tested this bar"
                continue
            if (
                account.get("halt")
                or account.get("pause")
                or frame in primary.get("frozen", [])
            ):
                s["status"] = "Risk pause"
                continue
            if ASSETS.get(symbol) == "Stock CFDs" and not stock_session(now):
                s["status"] = "Outside US session"
                continue
            if crypto:
                ref, btc = context(view, "BTC", frame, True)
                if (
                    primary.get("veto")
                    or not btc
                    or btc[-1][0] + step != end
                    or not ref.get("slow")
                ):
                    s["status"] = "News or missing BTC"
                    continue
                if (btc[-1][4] > ref["slow"]) != (side > 0):
                    s["status"] = "BTC disagrees"
                    continue
                cost = crypto_check(mid, mid, z["atr"], short=side < 0)
            else:
                cost = market_check(tick.bid, tick.ask, mid, z["atr"], short=side < 0)
            if not cost["passed"]:
                s["status"] = "Costs too high"
                continue
            low, high, stop = z["buy" if side > 0 else "sell"]
            target = z["sell"][0] if side > 0 else z["buy"][1]
            entry = tick.fill(side)
            if not low <= entry <= high or side * (target - entry) <= abs(entry - stop):
                s["status"] = "Fill or target outside limits"
                continue
            s.update(used=end, status="Opened")
            watch["open"][symbol] = {
                "symbol": symbol,
                "frame": frame,
                "side": side,
                "entry": entry,
                "quote": vars(tick),
                "opened": now,
                "marked": tick.at,
                "stop": stop,
                "target": target,
                "expires": now + 3 * step,
                "boundary": end + step,
                "net": forecast_result(symbol, side, tick, tick)[1],
            }
    if primary["done"]:
        for p in watch["open"].values():
            p.update(reason="Trial ended at last mark", closed=now, gap=True)
            watch["closed"].append(p)
        watch["open"].clear()
