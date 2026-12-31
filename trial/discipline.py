"""Entry and exit checks for the main paper accounts. No order or feed access."""

from itertools import pairwise
from math import isfinite

from conditions import condition

VERSION = "direction-v1"
GOLD_EMA = "Gold EMA 5/8"
PARTNER = {"M1": "M5", "M5": "M15", "M15": "M30", "M30": "H1", "H1": "M30"}
SECONDS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600}


def activate(book, now):
    book.setdefault("sizingStart", now)
    book.setdefault("netReview", {"start": now, "counts": {}, "recent": []})
    if book.get("policy") != VERSION:
        book.update(policy=VERSION, policyStart=now, policyBlocks={})


def blocked(book, reason):
    counts = book.setdefault("policyBlocks", {})
    counts[reason] = counts.get(reason, 0) + 1
    return reason


def aligned(rows, frame, now):
    step = SECONDS[frame]
    return (
        len(rows) >= 55
        and rows[-1][0] + step == now // step * step
        and all(isfinite(r[4]) and r[4] > 0 for r in rows)
        and all(b[0] - a[0] == step for a, b in pairwise(rows[-3:]))
    )


def direction(rows, other, frame, now, side, atr, reversal=False):
    from forward import ema

    if not aligned(rows, frame, now) or not isfinite(atr) or atr <= 0:
        return "Incomplete signal bars"
    regime = condition([r[4] for r in rows[-21:]])
    expected = "Range" if reversal else ("Rising" if side == 1 else "Falling")
    if regime != expected:
        return "Regime mismatch: " + regime
    peer = PARTNER[frame]
    if not aligned(other, peer, now):
        return peer + " unavailable"
    if reversal:
        # A reversal needs a turn in price and no opposing directional regime.
        bias = condition([r[4] for r in other[-21:]])
        if bias not in ("Range", "Rising" if side == 1 else "Falling"):
            return peer + " opposes reversal"
        if side * (rows[-1][4] - rows[-2][4]) <= 0:
            return "Reversal unconfirmed"
        return ""
    fast, slow = ema(rows, 5), ema(rows, 8)
    if side * (fast[-1] - slow[-1]) <= 0:
        return "EMA 5/8 disagrees"
    medium, long = ema(other, 20), ema(other, 50)
    if side * (medium[-1] - long[-1]) <= 0 or side * (long[-1] - long[-6]) <= 0:
        return peer + " trend disagrees"
    if abs(rows[-1][4] - ema(rows, 20)[-1]) > 1.5 * atr:
        return "Extended beyond 1.5 ATR"
    return ""


def crypto_rows(quotes, symbol, frame):
    item = quotes.get((symbol, frame))
    if not item:
        return []
    # Raw feed column six is volume. Do not pass it as the cached EMA 50.
    return item[0][["ts", "open", "high", "low", "close"]].iloc[:-1].values.tolist()


def crypto_gate(st, quotes, frame, symbol, agent, side, now, atr):
    from learning import exposure, returns

    active = [
        {"symbol": key, "side": p.get("side", 1)}
        for b in st["books"].values()
        for key, p in b["pos"].items()
    ]
    if any(p["symbol"] == symbol for p in active):
        return "Already held across timeframes"
    reason = direction(
        crypto_rows(quotes, symbol, frame),
        crypto_rows(quotes, symbol, PARTNER[frame]),
        frame,
        now,
        side,
        atr,
        agent == "bounce",
    )
    if reason or len(active) < 2:
        return reason
    histories = {
        s: returns(crypto_rows(quotes, s, "M5"), now)
        for s in {symbol, *(p["symbol"] for p in active)}
    }
    return exposure(active, symbol, side, histories)


def gold_gate(valid, frame, agent, side, now):
    data = valid["XAUUSD", frame]
    rows = data.get("candles", [])
    if frame == "M5" and agent == "Range reversal":
        return "M5 gold range reversal paused"
    if agent == GOLD_EMA:
        from forward import ema

        if not aligned(rows, frame, now):
            return "Incomplete signal bars"
        if not ema_aligned(rows, side):
            return "Gold EMA 20/50 disagrees"
        if abs(rows[-1][4] - ema(rows, 20)[-1]) > 1.5 * data["atr"]:
            return "Extended beyond 1.5 ATR"
        return ""
    peer = valid.get(("XAUUSD", PARTNER[frame]), {}).get("candles", [])
    reason = direction(
        rows, peer, frame, now, side, data["atr"], agent == "Range reversal"
    )
    if reason or agent == "Range reversal":
        return reason
    if not ema_aligned(rows, side):
        return "Gold EMA 20/50 disagrees"
    return ""


def ema_aligned(rows, side):
    from forward import ema

    return side * (ema(rows, 20)[-1] - ema(rows, 50)[-1]) > 0


def gold_cross(data, frame, now):
    """Fresh long/short crossover and current bias, from completed bars only."""
    from forward import crossover, ema
    from forward import direction as sign

    rows = data.get("candles", [])
    if not aligned(rows, frame, now) or data["end"] != rows[-1][0] + SECONDS[frame]:
        return 0, 0
    fast, slow = ema(rows, 5), ema(rows, 8)
    return crossover(fast, slow), sign(fast[-1] - slow[-1])


def confirmed_gold(valid, frame, side, now):
    """Tie-break existing signals only. A study cannot generate a main entry."""
    from forward import confirmation, signals

    data = valid["XAUUSD", frame]
    rows = data.get("candles", [])
    other = valid.get(("XAUUSD", PARTNER[frame]))
    if not aligned(rows, frame, now) or not aligned(
        (other or {}).get("candles", []), PARTNER[frame], now
    ):
        return False
    return signals(rows)["signals"]["stack"] == side and not confirmation(
        rows, other, frame, data["end"], side, data["atr"], False
    )


def giveback(p, net):
    """Tighten the sampled net floor without delaying any other exit."""
    if p.get("policy") != VERSION or not isfinite(net):
        return False
    peak = p["peakNet"] = max(net, p.get("peakNet", 0.0))
    floor = p.get("protectNet", 0.0)
    if peak >= p["initialRisk"] > 0:
        floor = max(floor, peak / 2)
    plan = p.get("plan")
    if plan and peak >= plan["reserve"] + 1.5 * plan["cost"]:
        # Crypto ledger P&L includes fees and slippage but no spread.
        floor = max(floor, plan["reserve"] + 1.1 * plan["cost"], peak / 2)
    if floor > 0:
        p["protectNet"] = floor
        return net <= floor
    return False
