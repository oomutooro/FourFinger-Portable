"""Main paper entries only. Price scenarios are not probability forecasts."""

from math import isfinite

from entry_costs import CRYPTO_FEE, CRYPTO_SLIP, CRYPTO_SPREAD, MARKET_SLIP

VERSION = "net-v1"
MIN_REWARD_RISK = 1.0


def stop_loss(entry, stop, side, group, *, usd_base=False, spread=0.0):
    """USD loss per modeled unit, including exit friction and both crypto fees."""
    if (
        side not in (-1, 1)
        or not all(isfinite(x) for x in (entry, stop, spread))
        or min(entry, stop) <= 0 or spread < 0 or side * (entry - stop) <= 0
    ):
        return None
    crypto = group == "Crypto"
    slip = CRYPTO_SLIP if crypto else MARKET_SLIP
    fee = CRYPTO_FEE if crypto else 0.0
    # Crypto records the slipped last price. Reserve half the spread on each leg.
    half = entry / (1 + side * slip) * CRYPTO_SPREAD / 2 if crypto else 0.0
    entry_fill = entry + side * half * (1 + side * slip)
    stop_fill = (stop - side * half) * (1 - side * slip)
    conversion = (stop if side > 0 else stop - spread) if usd_base else 1.0
    if min(stop_fill, conversion) <= 0:
        return None
    loss = (side * (entry_fill - stop_fill) + fee * (entry_fill + stop_fill)) / conversion
    return loss if isfinite(loss) and loss > 0 else None


def calculate(rows, bid, ask, atr, side, group, *, usd_base=False, qty=None):
    """Use only completed candles. Default size is a $100 dashboard illustration.

    Quotes at the objective and stop assume an unchanged absolute spread. Crypto
    fills use the last price, so reserve an estimated spread in the plan only.
    """
    from entry_lab import levels

    unavailable = {"passed": False, "reason": "Net plan unavailable"}
    if (
        side not in (-1, 1)
        or not all(isinstance(x, (int, float)) and isfinite(x) for x in (bid, ask, atr))
        or not (0 < bid <= ask and atr > 0)
        or len(rows) < 21
        or any(
            len(r) < 5 or not all(isfinite(x) and x > 0 for x in r[2:5])
            for r in rows[-52:]
        )
    ):
        return unavailable
    crypto = group == "Crypto"
    fee = CRYPTO_FEE if crypto else 0.0
    slip = CRYPTO_SLIP if crypto else MARKET_SLIP
    multiple = 2.5 if group in ("Metals", "Forex") else 3.0
    mid = (bid + ask) / 2
    spread = mid * CRYPTO_SPREAD if crypto else ask - bid
    half = spread / 2
    entry_quote = mid + side * half
    entry_fill = entry_quote * (1 + side * slip)
    actual_entry = mid * (1 + side * slip) if crypto else entry_fill
    stop = actual_entry - side * 2 * atr
    if qty is None:
        qty = 100.0 if usd_base else 100.0 / actual_entry
    if not isfinite(qty) or qty <= 0 or stop <= 0:
        return unavailable

    # Do not project through resistance for a buy or support for a sell.
    level_name = "resistance" if side > 0 else "support"
    barrier = levels(rows, mid)[level_name]
    drift = max(0.0, side * (mid - rows[-1][4]))
    distance = max(0.0, 3 * atr - drift)
    limit = "3 ATR less drift"
    if barrier is not None and abs(barrier - mid) <= distance:
        distance = abs(barrier - mid)
        limit = level_name
    objective = mid + side * distance
    exit_quote = objective - side * half
    exit_fill = exit_quote * (1 - side * slip)
    # Markets stop levels already refer to the executable bid or ask.
    loss = stop_loss(actual_entry, stop, side, group, usd_base=usd_base, spread=spread)
    if loss is None or min(objective - half, exit_quote) <= 0:
        return unavailable
    # Match the portfolio's USD-base conversion even for rejected loss scenarios.
    conversion = (
        objective + half if side * (exit_fill - entry_fill) >= 0 else objective - half
    )
    scale = qty / conversion if usd_base else qty
    gross = distance * scale
    fees = fee * (entry_fill + exit_fill) * scale
    slippage = slip * (entry_quote + exit_quote) * scale
    spread_cost = spread * scale
    cost = fees + slippage + spread_cost
    net = gross - cost
    risk = loss * qty
    if not all(isfinite(v) for v in (cost, net, risk, objective)) or risk <= 0:
        return unavailable
    reason = ""
    if gross < multiple * cost:
        reason = "Target too small for costs"
    elif net < MIN_REWARD_RISK * risk:
        reason = "Net reward below stop risk"
    return {
        "version": VERSION,
        "passed": not reason,
        "reason": reason,
        "multiple": multiple,
        "limit": limit,
        "objective": objective,
        "exposure": qty if usd_base else qty * actual_entry,
        "stop": stop,
        "gross": gross,
        "fees": fees,
        "slippage": slippage,
        "spread": spread_cost,
        "reserve": spread_cost if crypto else 0.0,
        "cost": cost,
        "net": net,
        "risk": risk,
        "ratio": net / risk,
    }


def screen(book, plan, symbol, frame, agent, side):
    """Keep the most recent rejected plans without adding a separate ledger."""
    review = book.setdefault(
        "netReview", {"start": book["at"], "counts": {}, "recent": []}
    )
    reason = plan["reason"]
    counts = review["counts"]
    key = reason or "Qualified"
    counts[key] = counts.get(key, 0) + 1
    if reason:
        item = {
            "symbol": symbol,
            "frame": frame,
            "agent": agent,
            "side": side,
            "entry_time": book["at"],
            "plan": plan,
        }
        review["recent"] = (review["recent"] + [item])[-20:]
    return reason
