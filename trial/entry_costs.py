"""Pre-entry checks only. A volatility budget is not a price forecast."""

from math import isfinite

VERSION = "room-v1"
# Crypto klines have no bid/ask. Reserve two basis points for the complete spread
# when screening a trade. Actual crypto ledger fills retain the trial cost model.
CRYPTO_SPREAD = 0.0002
CRYPTO_FEE = 0.001
CRYPTO_SLIP = 0.0005
MARKET_SLIP = 0.0001


def check(bid, ask, close, atr, *, fee, slip, multiple, estimated=False, short=False):
    """Check round-trip break-even at a constant absolute spread, in quote units."""
    values = (bid, ask, close, atr, fee, slip, multiple)
    if not all(isinstance(v, (int, float)) and isfinite(v) for v in values) or not (
        0 < bid <= ask and close > 0 and atr > 0 and multiple > 0 and 0 <= fee < 1 and 0 <= slip < 1
    ):
        return {"passed": False, "reason": "Cost check unavailable"}
    mid = (bid + ask) / 2
    outlay = ask * (1 + slip) * (1 + fee)
    exit_factor = (1 - slip) * (1 - fee)
    # For simulated shorts, sell the bid first and buy back at a lower ask.
    # A move in the intended direction consumes some of the original budget.
    if short:
        break_even = ask - bid * exit_factor / ((1 + slip) * (1 + fee))
        drift = max(0, close - mid)
    else:
        break_even = outlay / exit_factor - bid
        drift = max(0, mid - close)
    room = max(0, multiple * atr - drift)
    minimum = 2 * break_even
    bp = 10000 / mid
    if not all(
        isfinite(x) for x in (outlay, break_even, drift, room, minimum, bp, room * bp, minimum * bp)
    ):
        return {"passed": False, "reason": "Cost check unavailable"}
    passed = room >= minimum
    return {
        "passed": passed,
        "reason": "" if passed else f"Costs: {room * bp:.2f} bp room, {minimum * bp:.2f} bp needed",
        "room": room * bp,
        "breakEven": break_even * bp,
        "minimum": minimum * bp,
        "spread": (ask - bid) * bp,
        "estimated": estimated,
        "multiple": multiple,
        "drift": drift * bp,
        "fee": fee * 10000,
        "slip": slip * 10000,
    }


def crypto_check(price, close, atr, *, short=False):
    half = price * CRYPTO_SPREAD / 2
    return check(
        price - half,
        price + half,
        close,
        atr,
        fee=CRYPTO_FEE,
        slip=CRYPTO_SLIP,
        multiple=2,
        estimated=True,
        short=short,
    )


def market_check(bid, ask, close, atr, *, short=False):
    return check(bid, ask, close, atr, fee=0.0, slip=MARKET_SLIP, multiple=1, short=short)
